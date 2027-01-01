"""Phase 1 discovery API. The existing /gaps routes remain the research baseline."""
from concurrent.futures import Future, TimeoutError
from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.record import CollectedRecord
from backend.app.services.ml.embeddings import EmbeddingUnavailable
from backend.app.services.ml.opportunity_engine import (
    DEFAULT_THRESHOLD, MAX_RECORDS, MAX_TEXT, Signal, discover_opportunities,
)

router = APIRouter(prefix="/opportunities", tags=["Semantic Opportunity Discovery"])
_scan_lock = Lock()
_inflight_guard = Lock()
_inflight = {}


class DiscoveryRequest(BaseModel):
    max_records: int = Field(default=500, ge=2, le=MAX_RECORDS)
    min_cluster_size: int = Field(default=2, ge=2, le=50)
    similarity_threshold: float = Field(default=DEFAULT_THRESHOLD, ge=0.05, le=0.99)
    top_k: int = Field(default=20, ge=1, le=100)
    method: Literal["lsa", "sentence-transformer"] = "lsa"


class EvidenceResponse(BaseModel):
    record_id: int
    title: str
    problem_excerpt: str
    url: str
    source_name: str | None
    source_type: str | None
    source_host: str | None
    published_at: str | None
    collected_at: str | None
    similarity_to_representative: float


class OpportunityResponse(BaseModel):
    cluster_id: str
    title: str
    representative_record_id: int
    status: Literal["unvalidated_hypothesis"]
    evidence_score: float
    score_components: dict[str, float]
    support_count: int
    source_host_count: int
    source_hosts: list[str]
    evidence_record_ids: list[int]
    evidence: list[EvidenceResponse]
    suggested_next_step: str


class DiscoveryResponse(BaseModel):
    requested_backend: str
    embedding_backend: str
    records_scanned: int
    candidate_count: int
    duplicate_count: int
    unique_candidate_count: int
    unclustered_count: int
    cluster_count: int
    similarity_threshold: float
    opportunities: list[OpportunityResponse]
    limitations: list[str]


@router.post("/discover", response_model=DiscoveryResponse)
def discover(request: DiscoveryRequest, db: Session = Depends(get_db)):
    """Scan recent stored records without mutating the database or fetching URLs."""
    # Only overlapping identical scans of this single workspace share a result.
    # Never retain results across scans or wait while holding a SQL connection.
    key = (db.info.get("workspace"), request.model_dump_json())
    with _inflight_guard:
        future = _inflight.get(key)
        leader = future is None
        if leader:
            future = _inflight[key] = Future()
    if not leader:
        try:
            return future.result(timeout=60)
        except TimeoutError:
            raise HTTPException(503, "Scan still running", headers={"Retry-After": "5"})
    try:
        result = _run_scan(request, db)
        future.set_result(result)
        return result
    except Exception as exc:
        future.set_exception(exc)
        raise
    finally:
        with _inflight_guard:
            _inflight.pop(key, None)


def _run_scan(request, db):
    if not _scan_lock.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="A discovery scan is already running.")
    try:
        # Select a small bounded projection rather than loading unbounded content.
        rows = db.query(
            CollectedRecord.id, CollectedRecord.title,
            func.substr(CollectedRecord.description, 1, MAX_TEXT).label("description"),
            func.substr(CollectedRecord.content, 1, MAX_TEXT).label("content_excerpt"),
            CollectedRecord.original_url, CollectedRecord.source_name,
            CollectedRecord.source_type, CollectedRecord.published_at,
            CollectedRecord.collected_at,
        ).order_by(
            CollectedRecord.collected_at.desc(), CollectedRecord.id.desc()
        ).limit(request.max_records).all()
        signals = [
            Signal(
                record_id=row.id, title=row.title,
                text="\n".join(filter(None, (row.description, row.content_excerpt))),
                url=row.original_url, source_name=row.source_name,
                source_type=row.source_type, published_at=row.published_at,
                collected_at=row.collected_at,
            )
            for row in rows
        ]
        return discover_opportunities(
            signals, method=request.method, min_cluster_size=request.min_cluster_size,
            similarity_threshold=request.similarity_threshold, top_k=request.top_k,
        )
    except EmbeddingUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        _scan_lock.release()
