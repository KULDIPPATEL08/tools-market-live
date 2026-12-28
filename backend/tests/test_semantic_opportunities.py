"""Offline tests using invented signals, never live providers or seeded data."""
from datetime import datetime

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api import opportunities
from backend.app.core.database import Base, get_db
from backend.app.main import app
from backend.app.models.gap import Gap
from backend.app.models.record import CollectedRecord
from backend.app.services.ml import embeddings
from backend.app.services.ml.opportunity_engine import (
    MAX_RECORDS, Signal, discover_opportunities,
)


def signal(i, title, url=None, text=""):
    return Signal(
        i, title, text, url or f"https://source{i}.example/thread",
        published_at=datetime(2026, 1, 1),
    )


def sample():
    return [
        signal(1, "Manual invoice reconciliation takes hours every month"),
        signal(2, "Invoice reconciliation is manual and time-consuming"),
        signal(3, "We need automated invoice reconciliation for monthly billing"),
        signal(4, "Manual password reset requests are too slow"),
        signal(5, "Manual password reset workflow takes hours"),
        signal(6, "New graphics card announced today"),
        signal(7, "Need an alternative to spreadsheet inventory counting"),
    ]


def test_actual_cpu_path_groups_related_problems_and_keeps_citations():
    result = discover_opportunities(sample(), similarity_threshold=0.22)
    assert result["embedding_backend"] == "tfidf-cosine"
    groups = [set(item["evidence_record_ids"]) for item in result["opportunities"]]
    assert {1, 2} in groups
    assert {4, 5} in groups
    assert not any(6 in group for group in groups)
    assert result["candidate_count"] == 6
    assert result["records_scanned"] == 7
    assert sum(len(group) for group in groups) + result["unclustered_count"] == 6
    for item in result["opportunities"]:
        assert item["status"] == "unvalidated_hypothesis"
        assert 0 <= item["evidence_score"] <= 100
        assert all(0 <= value <= 1 for value in item["score_components"].values())
        for evidence in item["evidence"]:
            original = sample()[evidence["record_id"] - 1]
            assert evidence["url"] == original.url
            assert evidence["title"] == original.title
            assert evidence["published_at"] == "2026-01-01T00:00:00"


def test_reproducible_order_and_result_limit():
    rows = sample()
    first = discover_opportunities(rows, similarity_threshold=0.22)
    second = discover_opportunities(list(reversed(rows)), similarity_threshold=0.22)
    assert first == second
    limited = discover_opportunities(rows, similarity_threshold=0.22, top_k=1)
    assert limited["cluster_count"] == first["cluster_count"]
    assert limited["opportunities"] == first["opportunities"][:1]


def test_reposts_url_tracking_and_near_duplicates_do_not_inflate_support():
    original = "Manual invoice reconciliation takes hours every month for our small accounting team and delays payment collection"
    rows = [
        signal(1, original, "https://example.org/invoice?utm_source=a"),
        signal(2, original, "https://repost.example/copy"),
        signal(3, "Invoice reconciliation is manual and slow", "https://example.org/invoice?utm_source=b"),
        signal(4, original + " today", "https://other.example/repost"),
        signal(5, "Manual invoice reconciliation takes hours and delays payments"),
    ]
    result = discover_opportunities(rows, similarity_threshold=0.15)
    assert result["candidate_count"] == 5
    assert result["duplicate_count"] == 3
    assert result["unique_candidate_count"] == 2
    assert result["opportunities"][0]["evidence_record_ids"] == [1, 5]
    assert result["opportunities"][0]["source_host_count"] == 2


def test_same_host_is_not_counted_as_multiple_hosts():
    rows = [
        signal(1, "Manual invoice reconciliation takes hours", "https://www.example.org/1"),
        signal(2, "Manual invoice reconciliation is too slow", "https://example.org/2"),
    ]
    opportunity = discover_opportunities(rows, similarity_threshold=0.2)["opportunities"][0]
    assert opportunity["support_count"] == 2
    assert opportunity["source_host_count"] == 1
    assert opportunity["source_hosts"] == ["example.org"]


def test_problem_candidate_can_be_in_description():
    rows = [
        signal(1, "Monthly billing", text="Manual invoice reconciliation takes hours."),
        signal(2, "Accounting workflow", text="Manual invoice reconciliation is too slow."),
    ]
    assert discover_opportunities(rows, similarity_threshold=0.1)["candidate_count"] == 2


@pytest.mark.parametrize("rows", [[], [signal(1, "Need better tools")], [signal(1, "Product launch today")]])
def test_empty_or_insufficient_records(rows):
    result = discover_opportunities(rows)
    assert result["opportunities"] == []
    assert result["embedding_backend"] == "not-run"


def test_lsa_backend_is_exercised_with_real_vectors():
    # Enough distinct documents to trigger actual latent semantic analysis.
    texts = [
        "manual invoice reconciliation takes hours",
        "manual invoice reconciliation delays payment",
        "invoice reconciliation is too slow",
        "password reset fails for employees",
        "manual password reset creates tickets",
        "password reset is too slow",
        "inventory management lacks barcode support",
        "inventory management needs barcode scanning",
        "manual inventory tracking takes hours",
    ]
    matrix, method = embeddings.similarity_matrix(texts, "lsa")
    assert method == "tfidf-lsa-hybrid"
    assert matrix.shape == (9, 9)
    assert np.isfinite(matrix).all()
    assert np.allclose(matrix, matrix.T)
    assert np.allclose(np.diag(matrix), 1.0)
    assert matrix[0, 1] > matrix[0, 7]
    result = discover_opportunities([signal(i + 1, text) for i, text in enumerate(texts)])
    groups = {frozenset(item["evidence_record_ids"]) for item in result["opportunities"]}
    assert result["embedding_backend"] == "tfidf-lsa-hybrid"
    assert groups == {frozenset({1, 2, 3}), frozenset({4, 5, 6}), frozenset({7, 8})}


def test_empty_vocabulary_does_not_create_artificial_similarity():
    matrix, method = embeddings.similarity_matrix(["the and", "is or"], "lsa")
    assert method == "empty-vocabulary"
    assert np.array_equal(matrix, np.eye(2))


def test_local_model_path_uses_semantics_without_shared_terms(monkeypatch, tmp_path):
    # Synthetic model embeddings exercise the contextual backend contract;
    # this test does not claim an actual pretrained model was evaluated.
    class LocalModel:
        def encode(self, texts, **kwargs):
            assert kwargs["batch_size"] == 16
            assert kwargs["normalize_embeddings"] is True
            return np.array([[1, 0], [0.99, 0.01], [0, 1]], dtype=np.float32)

    monkeypatch.setenv("SCOUTBOARD_EMBEDDING_MODEL_PATH", str(tmp_path))
    monkeypatch.setattr(embeddings, "_local_model", lambda path: LocalModel())
    rows = [
        signal(1, "Manual bookkeeping takes hours"),
        signal(2, "Wish spreadsheets updated automatically"),
        signal(3, "Password reset failures frustrate staff"),
    ]
    result = discover_opportunities(rows, method="sentence-transformer", similarity_threshold=0.7)
    assert result["embedding_backend"] == "sentence-transformer"
    assert result["opportunities"][0]["evidence_record_ids"] == [1, 2]
    assert result["unclustered_count"] == 1


def test_local_model_is_explicit_and_missing_configuration_is_not_silent(monkeypatch):
    monkeypatch.delenv("SCOUTBOARD_EMBEDDING_MODEL_PATH", raising=False)
    with pytest.raises(embeddings.EmbeddingUnavailable):
        discover_opportunities(sample(), method="sentence-transformer")


def test_bounds_are_enforced_at_service_boundary():
    with pytest.raises(ValueError):
        discover_opportunities([signal(i, "Need new tools") for i in range(MAX_RECORDS + 1)])
    with pytest.raises(ValueError):
        discover_opportunities(sample(), similarity_threshold=0)
    with pytest.raises(ValueError):
        discover_opportunities(sample(), min_cluster_size=1)


@pytest.fixture
def api_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        for item in sample():
            db.add(CollectedRecord(
                id=item.record_id, title=item.title, description=item.text,
                original_url=item.url, content_fingerprint=f"{item.record_id:064x}",
                published_at=item.published_at, collected_at=item.published_at,
            ))
        db.commit()

    def override():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override
    try:
        # Avoid Scoutboard's global startup seed; tables are wholly test-owned.
        yield TestClient(app), Session
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_api_registered_in_real_application_and_read_only(api_db):
    client, Session = api_db
    response = client.post("/api/v1/opportunities/discover", json={"similarity_threshold": 0.22})
    assert response.status_code == 200
    output = response.json()
    assert len(output["opportunities"]) == 2
    with Session() as db:
        assert db.query(CollectedRecord).count() == 7
        assert db.query(Gap).count() == 0
    assert "/api/v1/gaps/detect" in client.get("/api/v1/openapi.json").json()["paths"]


def test_api_bounds_and_recent_record_limit(api_db):
    client, _ = api_db
    assert client.post("/api/v1/opportunities/discover", json={"max_records": 1001}).status_code == 422
    assert client.post("/api/v1/opportunities/discover", json={"method": "remote"}).status_code == 422
    result = client.post("/api/v1/opportunities/discover", json={"max_records": 2}).json()
    assert result["records_scanned"] == 2


def test_api_missing_model_and_busy_scan(api_db, monkeypatch):
    client, _ = api_db
    monkeypatch.delenv("SCOUTBOARD_EMBEDDING_MODEL_PATH", raising=False)
    response = client.post("/api/v1/opportunities/discover", json={"method": "sentence-transformer"})
    assert response.status_code == 503
    assert client.post("/api/v1/opportunities/discover", json={}).status_code == 200
    assert opportunities._scan_lock.acquire(blocking=False)
    try:
        assert client.post("/api/v1/opportunities/discover", json={}).status_code == 429
    finally:
        opportunities._scan_lock.release()
