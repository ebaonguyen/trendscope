"""The Dec 20 run is a frozen evaluation baseline (experiments/baselines/2026-12-20). Fast tests check it is
intact; slow tests (TRENDSCOPE_SLOW_TESTS=1, run by verify.py --tier regress) replay it."""
import json
import os
import shutil

import pandas as pd
import pytest

from trendscope.ml import baseline, quality
from trendscope.ml.experiment import deep_merge

DEC20_BOARD = ["skydive", "internet friends", "freeze dried candy", "stanley cup tumbler", "muse", "archive"]
# What the Dec 20 run was configured with and has since been removed (Bluesky) or blocklisted, both in Dec 2026.
BLUESKY_QUERIES = ["blind box", "pop mart", "collectible", "squishy", "plushie", "mechanical keyboard",
                   "keyboard switches", "new gadget", "meme", "brainrot", "viral trend", "meme template", "meme format",
                   "new meme", "dessert", "new snack", "viral recipe", "bakery", "skincare", "sneakers", "viral makeup",
                   "new show", "binge watching", "new album", "new hobby", "run club", "crochet", "new game", "indie game"]
BLOCKED_SINCE = {"box office", "crochet", "internet meme", "shortsfeed"}
LEGACY = {"generic_terms": {"enabled": False}, "level_scoring": {"enabled": False},
          "leaderboard": {"confirm_by": "sources"}, "tag_only_terms": {"enabled": False}}
slow = pytest.mark.skipif(not os.environ.get("TRENDSCOPE_SLOW_TESTS"), reason="set TRENDSCOPE_SLOW_TESTS=1")


def test_dec20_baseline_is_intact():
    assert baseline.verify("2026-12-20") == []
    m = baseline.load_manifest("2026-12-20")
    assert m["as_of"] == "2026-12-19" and m["source_commit"].startswith("9cfcc09")


def test_dec20_original_run_is_what_was_reported():
    o = baseline.original("2026-12-20")
    s = baseline.summarize(o["leaderboard"], o["trend_scores"], o["wiki_breakouts"])
    assert s["board_terms"] == DEC20_BOARD
    assert (s["rising"], s["brand_new"], s["confirmed_2plus"]) == (6, 2, 0)
    assert s["wiki_breakouts_z"]["max"] > 100_000  # the bug the baseline documents


def test_a_changed_frozen_file_is_detected(tmp_path):
    src = baseline.BASELINES_DIR / "2026-12-20"
    (tmp_path / "b" / "original").mkdir(parents=True)
    shutil.copy(src / "original" / "leaderboard.parquet", tmp_path / "b" / "original" / "leaderboard.parquet")
    files = {"original/leaderboard.parquet": baseline._sha(tmp_path / "b" / "original" / "leaderboard.parquet")}
    (tmp_path / "b" / "manifest.json").write_text(json.dumps({"as_of": "2026-12-19", "files": files}))
    assert baseline.verify("b", tmp_path) == []
    pd.read_parquet(src / "original" / "leaderboard.parquet").head(1).to_parquet(
        tmp_path / "b" / "original" / "leaderboard.parquet")
    assert baseline.verify("b", tmp_path) == ["original/leaderboard.parquet"]


def test_freeze_never_overwrites():
    with pytest.raises(FileExistsError):
        baseline.freeze(pd.Timestamp("2026-12-19").date(), "HEAD", "2026-12-20")


@slow
def test_replay_with_the_old_settings_reproduces_the_dec20_run(monkeypatch):
    now, blocked = quality.query_terms(), quality.blocklist()
    then = {t for q in BLUESKY_QUERIES for t in (q, q.replace(" ", ""), *q.split())}
    monkeypatch.setattr(quality, "query_terms", lambda: now | then)
    monkeypatch.setattr(quality, "blocklist", lambda: blocked - BLOCKED_SINCE)
    r = baseline.replay("2026-12-20", deep_merge(baseline.detection(), LEGACY))
    o = baseline.original("2026-12-20")
    assert list(r["board"]["term"]) == DEC20_BOARD
    assert r["board"]["trend_score"].tolist() == pytest.approx(o["leaderboard"]["trend_score"].tolist(), abs=0.01)
    k = ["source", "category", "term"]
    a, b = o["trend_scores"].set_index(k).sort_index(), r["scores"].set_index(k).sort_index()
    assert a.index.equals(b.index)
    assert (a["zscore"] - b["zscore"]).abs().max() < 0.01
    assert r["wiki"].head(30)["term"].tolist() == o["wiki_breakouts"]["term"].tolist()


@slow
def test_current_scoring_against_the_dec20_baseline():
    ev = baseline.evaluate("2026-12-20")
    c = ev["current"]
    assert ev["tampered"] == []
    assert "archive" in {r["term"] for r in ev["rejected"]}
    assert {"skydive", "muse"} <= set(c["board_terms"])  # specific terms survive
    assert "internet friends" not in c["board_terms"]    # marked noise: everyday words, not a name
    assert c["wiki_breakouts_z_over_1000"] == 0 and c["wiki_breakouts_all_z"]["max"] < 100
    assert c["rising"] <= ev["original"]["rising"]  # precision work, not a bigger board
