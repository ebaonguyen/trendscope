from datetime import date

import pandas as pd

from trendscope import datacheck, storage

RUN = date(2026, 6, 10)


def _post(i, **kw):
    row = {"id": f"p{i}", "source": "hackernews", "category": "c", "channel": "u", "created_at": pd.Timestamp(RUN, tz="UTC"),
           "title": "t", "body": "", "score": 1, "num_comments": 0, "url": ""}
    return row | kw


def _land(tmp_path, monkeypatch, rows, run=RUN):
    monkeypatch.setattr(storage, "RAW_DIR", tmp_path)
    storage.ensure_schemas()
    storage.write_raw("hn_posts", pd.DataFrame(rows), run)


def test_clean_file_has_no_issues(tmp_path, monkeypatch):
    _land(tmp_path, monkeypatch, [_post(1), _post(2)])
    assert datacheck.check_raw("hn_posts", RUN) == []


def test_flags_nulls_duplicate_keys_future_timestamps_and_gaps(tmp_path, monkeypatch):
    future = pd.Timestamp("2027-01-01", tz="UTC")
    _land(tmp_path, monkeypatch, [_post(1), _post(1, score=5), _post(3, created_at=future), _post(4, id=None)])
    _land(tmp_path, monkeypatch, [_post(9)], run=date(2026, 6, 13))
    got = {(i["level"], i["check"]) for i in datacheck.check_raw("hn_posts", date(2026, 6, 13))}
    assert ("error", "nulls") in got
    assert ("warning", "duplicates") in got
    assert ("warning", "timestamps") in got
    assert ("warning", "run gaps") in got


def test_missing_schema_file_is_an_error(tmp_path, monkeypatch):
    _land(tmp_path, monkeypatch, [_post(1)])
    (tmp_path / "hn_posts" / "_schema.parquet").unlink()
    assert any(i["level"] == "error" and "_schema" in i["detail"] for i in datacheck.check_raw("hn_posts", RUN))


def test_wrong_type_is_an_error_and_stale_data_a_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "RAW_DIR", tmp_path)
    storage.ensure_schemas()
    df = pd.DataFrame([_post(1)]).astype({"score": str})
    df.to_parquet(tmp_path / "hn_posts" / f"{RUN}.parquet", index=False)
    got = {(i["level"], i["check"]) for i in datacheck.check_raw("hn_posts", date(2026, 7, 1))}
    assert ("error", "schema") in got and ("warning", "freshness") in got


def test_leaderboard_mart_columns(tmp_path, monkeypatch):
    monkeypatch.setattr(datacheck, "MARTS_DIR", tmp_path)
    pd.DataFrame({"term": ["x"]}).to_parquet(tmp_path / "leaderboard.parquet")
    issues = [i for i in datacheck.check_marts() if i["dataset"] == "marts/leaderboard"]
    assert any(i["level"] == "error" and i["check"] == "columns" for i in issues)


def test_list_columns_and_missing_whole_numbers_are_not_errors(tmp_path, monkeypatch):
    """Both are how pandas writes our own schemas: list columns once crashed the check, float ints failed it."""
    monkeypatch.setattr(storage, "RAW_DIR", tmp_path)
    storage.ensure_schemas()
    video = {"video_id": "v", "fetched_at": pd.Timestamp(RUN, tz="UTC"), "tags": ["a", "b"], "hashtags": ["c"]}
    storage.write_raw("yt_video_meta", pd.DataFrame([video, video | {"video_id": "w", "tags": []}]), RUN)
    storage.write_raw("roblox_games", pd.DataFrame([{"rank": 1}, {"rank": None}]), RUN)
    for dataset, col in [("yt_video_meta", "tags"), ("roblox_games", "rank")]:
        assert not [i for i in datacheck.check_raw(dataset, RUN) if i["check"] == "schema" and f"{col} is" in i["detail"]]


def test_fractions_in_a_whole_number_column_are_an_error(tmp_path, monkeypatch):
    _land(tmp_path, monkeypatch, [_post(1)])
    path = tmp_path / "hn_posts" / f"{RUN}.parquet"
    pd.read_parquet(path).assign(score=1.5).to_parquet(path, index=False)
    assert any(i["check"] == "schema" and "score" in i["detail"] for i in datacheck.check_raw("hn_posts", RUN))
