from datetime import date, timedelta

import pandas as pd

from trendscope import health, review, storage

TODAY = date(2026, 12, 15)


def _land(dataset, day, n):
    path = storage.RAW_DIR / dataset / f"{day}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"x": range(n)}).to_parquet(path)


def test_health_flags_missing_and_low_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "RAW_DIR", tmp_path)
    for d in range(1, 5):
        for ds in ("hn_posts", "wiki_top", "gtrends"):
            _land(ds, TODAY - timedelta(days=d), 1000)
    _land("hn_posts", TODAY, 900)   # normal
    _land("wiki_top", TODAY, 100)   # a tenth of usual
    status = health.check(TODAY).set_index("dataset")["status"]  # gtrends: nothing today
    assert status["hn_posts"] == "ok"
    assert status["wiki_top"].startswith("ALERT: low")
    assert status["gtrends"] == f"ALERT: no rows today (last data {TODAY - timedelta(days=1)})"
    assert status["reddit_posts"] == "not collected yet"


def test_fetch_days_backfills_missed_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "RAW_DIR", tmp_path)
    assert storage.fetch_days("hn_posts", 45, 2) == 45   # first run
    _land("hn_posts", date.today() - timedelta(days=1), 1)
    assert storage.fetch_days("hn_posts", 45, 2) == 2    # ran yesterday
    _land("hn_posts", date.today() - timedelta(days=6), 1)
    (tmp_path / "hn_posts" / f"{date.today() - timedelta(days=1)}.parquet").unlink()
    assert storage.fetch_days("hn_posts", 45, 2) == 7    # missed 5 days
    _land("hn_posts", date.today() - timedelta(days=100), 1)
    (tmp_path / "hn_posts" / f"{date.today() - timedelta(days=6)}.parquet").unlink()
    assert storage.fetch_days("hn_posts", 45, 2) == 45   # capped


def _board(day, scores):
    return pd.DataFrame({"term": list(scores), "category": "food", "trend_score": list(scores.values()),
                         "as_of": day})


def test_review_log_keeps_verdicts_and_scores_precision(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "PATH", tmp_path / "review.csv")
    monkeypatch.setattr(review, "blocklist", lambda: frozenset({"weekend"}))
    review.update(_board(TODAY, {"matcha": 40.0, "lol": 30.0, "weekend": 20.0}))
    log = review.load()
    log["verdict"] = log["term"].map({"matcha": "real", "lol": "Noise", "weekend": "noise"})
    log.to_csv(review.PATH, index=False)

    log = review.update(_board(TODAY + timedelta(days=1), {"matcha": 55.0, "labubu": 35.0}))
    row = log.set_index("term").loc["matcha"]
    assert (row["verdict"], row["first_seen"], row["last_seen"], row["peak_score"]) == \
        ("real", str(TODAY), str(TODAY + timedelta(days=1)), 55.0)
    assert len(log) == 4

    log = review.load()
    prec = review.precision(log).set_index("week").loc["all weeks"]
    assert (prec["real"], prec["noise"], prec["unmarked"]) == (1, 2, 1)
    assert round(prec["precision"], 2) == 0.33
    assert review.blocklist_suggestions(log) == ["lol"]   # "weekend" is already blocked


def test_a_time_limited_source_alerts_only_when_it_lands_nothing(tmp_path, monkeypatch):
    files = {}
    for day, n in [(1, 800), (2, 800), (3, 800), (4, 70)]:
        path = tmp_path / f"{day}.parquet"
        pd.DataFrame({"x": range(n)}).to_parquet(path)
        files[date(2026, 12, day)] = path
    monkeypatch.setattr(health.storage, "SCHEMAS", {"gdelt_news": None})
    monkeypatch.setattr(health.storage, "run_files", lambda _: files)
    assert health.check(date(2026, 12, 4))["status"].item() == "ok"
    assert health.check(date(2026, 12, 5))["status"].item().startswith("ALERT: no rows")
