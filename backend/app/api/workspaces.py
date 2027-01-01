"""Workspace-owned snapshots and Redis discovery jobs."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import Column, Integer, JSON
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from backend.app.core.database import Base, get_db, session_for
from backend.app.core.config import settings
from backend.app.api.opportunities import DiscoveryRequest, DiscoveryResponse, discover

router = APIRouter(prefix="/workspace", tags=["Workspace"])


class Shelf(Base):
    __tablename__ = "brief_shelf"
    id = Column(Integer, primary_key=True)
    items = Column(JSON, nullable=False)
    revision = Column(Integer, nullable=False)
    __mapper_args__ = {"version_id_col": revision}


class Briefs(BaseModel):
    items: list[dict] = Field(max_length=200)
    revision: int = Field(ge=0)


@router.get("/briefs")
def read(db: Session = Depends(get_db)):
    row = db.get(Shelf, 1)
    return Briefs(items=row.items, revision=row.revision) if row else Briefs(items=[], revision=0)


@router.put("/briefs")
def save(data: Briefs, db: Session = Depends(get_db)):
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm.exc import StaleDataError
    row = db.get(Shelf, 1)
    if data.revision != (row.revision if row else 0):
        raise HTTPException(409, "Briefs changed. Reload before saving.")
    if not row:
        row = Shelf(id=1)
        db.add(row)
    row.items = data.items
    try:
        db.commit()
    except (StaleDataError, IntegrityError):
        db.rollback()
        raise HTTPException(409, "Briefs changed. Reload before saving.")
    return {"revision": row.revision}


def queue():
    from redis import Redis
    from rq import Queue
    from rq.serializers import JSONSerializer
    if not settings.REDIS_URL:
        raise HTTPException(503, "No worker configured")
    return Queue(settings.QUEUE_NAME, connection=Redis.from_url(
        settings.REDIS_URL, socket_connect_timeout=3, socket_timeout=5
    ), serializer=JSONSerializer)


def run_discovery(workspace, payload):
    from backend.app import models  # register all mapped relationships in the worker
    with session_for(workspace) as db:
        result = discover(DiscoveryRequest(**payload), db)
        return jsonable_encoder(DiscoveryResponse(**result))


@router.post("/jobs", status_code=202)
def submit(payload: DiscoveryRequest, db: Session = Depends(get_db)):
    from redis.exceptions import RedisError
    workspace = db.info["workspace"]
    try:
        q = queue()
        if len(q) >= 100:
            raise HTTPException(429, "Queue full")
        job = q.enqueue(run_discovery, workspace, payload.model_dump(), job_timeout=180,
                        ttl=300, result_ttl=600, failure_ttl=600, meta={"workspace": workspace})
        return {"id": job.id}
    except RedisError:
        raise HTTPException(503, "Queue unavailable")


@router.get("/jobs/{job_id}")
def status(job_id: str, db: Session = Depends(get_db)):
    from redis.exceptions import RedisError
    try:
        q = queue()
        job = q.fetch_job(job_id)
        if not job or job.meta.get("workspace") != db.info["workspace"]:
            raise HTTPException(404, "Job unavailable")
        state = job.get_status().value
        return {"state": state, "result": job.return_value() if state == "finished" else None}
    except RedisError:
        raise HTTPException(503, "Queue unavailable")
