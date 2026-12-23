"""Copied posts aren't independent evidence, plus the ranking metrics and label sheet that measure it."""
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from trendscope import label_sheet
from trendscope.features import copy_key
from trendscope.ml import experiment, quality, scoring

AS_OF = date(2026, 12, 19)
ON = {"enabled": True}


def _scores(term, docs, share, source="bluesky"):
    return pd.DataFrame({"term": [term], "source": source, "category": "c", "recent_docs": docs, "text_share": share,
                         "rejected_reason": pd.Series([pd.NA], dtype=object)})


def test_copy_key_ignores_case_emoji_and_what_follows_the_first_line():
    a = copy_key("How Pinterest sees me: \n- character\n- plushie | ")
    assert a == copy_key("how pinterest sees me ♡\n\nwaaa this is nice | ") == "how pinterest sees me"
    # a short first line can't identify a template, so the whole text counts
    assert copy_key("good morning!\nnew kirby game today") != copy_key("good morning!\nbaking matcha cookies")
    assert copy_key(None) == ""


def test_pasted_text_is_rejected_and_independent_posts_are_not():
    out = quality.flag_copied_posts(_scores("aesthetic plushie", 38, 1 / 38), ON)
    assert out.loc[0, "rejected_reason"].startswith("copied posts: 38 accounts")
    for share in (0.5, 0.9, np.nan):  # at the bar, mostly original, and no text to judge
        assert quality.flag_copied_posts(_scores("kirby", 17, share), ON)["rejected_reason"].isna().all()


def test_other_sources_earlier_reasons_and_the_off_switch_are_respected(monkeypatch):
    hn = _scores("laravel rust", 13, 0.2, source="hackernews")  # one article resubmitted
    assert quality.flag_copied_posts(hn, ON)["rejected_reason"].isna().all()
    first = _scores("x", 38, 0.1).assign(rejected_reason="generic word")
    assert quality.flag_copied_posts(first, ON).loc[0, "rejected_reason"] == "generic word"
    copied = _scores("in this town", 38, 0.1)
    assert quality.flag_copied_posts(copied, {"enabled": False})["rejected_reason"].isna().all()
    assert quality.flag_copied_posts(copied.drop(columns="text_share"), ON)["rejected_reason"].isna().all()
    monkeypatch.setattr(quality, "allowlist", lambda: frozenset({"in this town"}))
    assert quality.flag_copied_posts(copied, ON)["rejected_reason"].isna().all()


def test_text_share_uses_the_recent_window_only():
    days = [AS_OF - timedelta(days=i) for i in range(31)]
    sig = pd.concat([
        pd.DataFrame({"date": days, "term": "steady", "docs": 10, "texts": 10}),
        pd.DataFrame({"date": days, "term": "pasted", "docs": [12] * 3 + [1] * 28, "texts": 1})])
    sig = sig.assign(source="bluesky", category="c", value=sig["docs"] * 10.0)
    out = scoring.score_series(sig, AS_OF).set_index("term")["text_share"]
    assert out["steady"] == 1.0 and out["pasted"] == pytest.approx(3 / 36)


def test_ranking_scores_terms_once_and_counts_noise_on_top():
    d2 = AS_OF + timedelta(days=1)
    flags = pd.DataFrame({"as_of": [AS_OF, AS_OF, d2, d2], "term": ["good", "bad", "good", "other"],
                          "trend_score": [30.0, 90.0, 40.0, 10.0]})
    labels = pd.DataFrame({"term": ["good", "bad"], "verdict": ["real", "noise"]})
    r = experiment.ranking(flags, labels)
    assert r["rank_auc"] == 0.0 and r["top1_noise"] == 1 and r["top3_precision"] == pytest.approx(2 / 3, abs=1e-3)
    assert experiment.ranking(flags[flags["term"] != "bad"], labels)["rank_auc"] is None


def test_label_sheet_pool_sample_and_recall():
    scores = pd.DataFrame({"term": ["seen", "missed", "missed", "falling"], "source": "bluesky", "category": "c",
                           "velocity": [2, 1, 1, -1], "emergence_score": [50, 8, 9, 5],
                           "as_of": [AS_OF, AS_OF - timedelta(days=1), AS_OF, AS_OF]})
    cand = label_sheet.pool(scores, {"seen"}, 0.32)
    assert list(cand["term"]) == ["missed"] and cand["as_of"].iloc[0] == AS_OF
    posts = pd.DataFrame({"source": "bluesky", "date": [AS_OF, AS_OF - timedelta(days=9)],
                          "text": ["the missed thing | ", "missed long ago | "]})
    sheet = label_sheet.sample(cand, posts, 10)
    assert sheet.loc[0, "examples"] == "the missed thing" and "emergence_score" not in sheet
    assert label_sheet.estimate(sheet, 5) == {"marked": 0, "recall": None}
    marked = pd.DataFrame({"verdict": ["real"] + ["noise"] * 9, "pool_size": "100"})
    est = label_sheet.estimate(marked, 30)
    assert est["recall"] == 0.75 and est["recall_low"] < 0.75 < est["recall_high"]
