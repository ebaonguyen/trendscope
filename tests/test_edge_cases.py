import pandas as pd
import requests

from trendscope import storage
from trendscope.ingest import http
from trendscope.ml import score, scoring


def test_quiet_day_with_no_qualifying_terms_does_not_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "MARTS_DIR", tmp_path)
    weak = pd.DataFrame({"term": ["meh"], "source": "reddit", "category": "c", "emergence_score": [5.0],
                         "velocity": 0.1, "zscore": 0.2, "recent_docs": [20], "is_new": False, "anomaly": False})
    board = scoring.leaderboard(weak)
    assert board.empty
    score._append_history(board)  # used to raise KeyError: 'trend_score'
    assert not (tmp_path / "leaderboard_history.parquet").exists()


def test_get_json_retries_after_a_dropped_connection(monkeypatch):
    class Ok:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": True}

    calls = []

    def fake_get(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise requests.ConnectionError("reset by peer")
        return Ok()

    monkeypatch.setattr(http._session, "request", fake_get)  # Session.get goes through .request
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    assert http.get_json("https://example.invalid") == {"ok": True}
    assert len(calls) == 2
