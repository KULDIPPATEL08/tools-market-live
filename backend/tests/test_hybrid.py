from types import SimpleNamespace

import numpy as np
from backend.app.services.search import hybrid


class Candidates:
    def __init__(self):
        self.rows = [SimpleNamespace(id=i, title=t, description="") for i,t in enumerate([
            "Parcel tracking failures", "Invoice matching workflow", "Manual invoice matching",
            "Payroll", "Project notes", "Travel", "Meeting notes", "Meeting calendar"
        ])]

    def query(self, *args):
        return self

    options = order_by = limit = query

    def all(self):
        return self.rows


def test_rank_and_abstain():
    db = Candidates()
    assert {r.id for r, _, _ in hybrid.rank(db, "invoice matching")} == {1,2}
    assert not hybrid.rank(db, "oranges")
    assert hybrid.rank(db, "track parcel")[0][0].id == 0


def test_optional_model_integration(monkeypatch):
    class Model:
        def predict(self, pairs, **kwargs):
            return np.array([8 if "Manual" in title else -8 for _, title in pairs])
    monkeypatch.setattr(hybrid.settings, "RERANKER_PATH", "/fixture")
    monkeypatch.setattr(hybrid, "_cross_encoder", lambda path: Model())
    row, _, method = hybrid.rank(Candidates(), "invoice matching")[0]
    assert row.id == 2 and "cross-encoder" in method
