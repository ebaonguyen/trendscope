from datetime import date, timedelta

import numpy as np
import pandas as pd

from trendscope import features as terms
from trendscope.ml import scoring

AS_OF = date(2026, 6, 30)


def _series(term, values, source="reddit", category="c"):
    start = AS_OF - timedelta(days=len(values) - 1)
    return pd.DataFrame({
        "date": [start + timedelta(days=i) for i in range(len(values))],
        "source": source, "category": category, "term": term,
        "value": values, "docs": [max(int(v), 0) for v in values],
    })


def test_extract_terms_drops_stopwords_and_builds_bigrams():
    got = terms.extract_terms("Anyone else obsessed with the new Labubu blind box?")
    assert "labubu" in got and "labubu blind" in got and "blind box" in got
    assert "anyone" not in got and "the" not in got


def test_spiking_series_outscores_flat_series():
    flat = _series("flat", [10] * 31)
    spike = _series("spike", [10] * 28 + [40, 60, 90])
    out = scoring.score_series(pd.concat([flat, spike]), AS_OF, recent_days=3, baseline_days=28)
    s = out.set_index("term")
    assert s.loc["spike", "emergence_score"] > s.loc["flat", "emergence_score"]
    assert s.loc["spike", "zscore"] > 5
    assert abs(s.loc["flat", "velocity"]) < 1e-9


def test_brand_new_term_is_flagged_new():
    new = _series("newthing", [0] * 28 + [5, 9, 14])
    out = scoring.score_series(new, AS_OF, 3, 28)
    assert bool(out.iloc[0]["is_new"])


def test_leaderboard_prefers_phrase_over_its_parts():
    rows = pd.DataFrame({
        "term": ["dubai", "dubai chocolate", "chocolate"], "source": "reddit", "category": "food",
        "emergence_score": [50.0, 48.0, 20.0], "velocity": 3.0, "zscore": 6.0,
        "recent_docs": [20, 19, 80], "is_new": False,
    })
    board = scoring.leaderboard(rows)
    assert "dubai chocolate" in set(board["term"])
    assert "dubai" not in set(board["term"])
    assert "chocolate" in set(board["term"])  # mostly used elsewhere, so it stays


def test_days_before_a_source_started_do_not_count_as_zero():
    # Source only collected for the last 14 days; a steady term must not look like it's rising.
    steady = _series("steady", [10] * 14)
    out = scoring.score_series(steady, AS_OF, 3, 28)
    s = out.set_index("term").loc["steady"]
    assert abs(s["velocity"]) < 1e-9 and abs(s["baseline_mean"] - 10) < 1e-9


def test_outage_day_is_skipped_not_zero():
    other = _series("other", [50] * 31)
    term = _series("steady", [10] * 31)
    gap = AS_OF - timedelta(days=10)  # the source collected nothing that day
    df = pd.concat([other, term])
    df = df[df["date"] != gap]
    s = scoring.score_series(df, AS_OF, 3, 28).set_index("term").loc["steady"]
    assert abs(s["baseline_mean"] - 10) < 1e-9 and abs(s["zscore"]) < 1e-9


def test_source_with_too_little_history_is_not_scored():
    assert scoring.score_series(_series("young", [5] * 6 + [50] * 3), AS_OF, 3, 28).empty


def test_one_new_post_is_not_a_big_zscore():
    # ~200 posts/day: one post = 5 per 1,000. Brand-new term with a single post yesterday.
    n = 31
    base = pd.DataFrame({"date": [AS_OF - timedelta(days=n - 1 - i) for i in range(n)], "source": "bluesky",
                         "category": "c", "term": "busy", "value": 500.0, "docs": 100})
    one = pd.DataFrame({"date": [AS_OF], "source": "bluesky", "category": "c", "term": "lonely",
                        "value": [5.0], "docs": [1]})
    s = scoring.score_series(pd.concat([base, one]), AS_OF, 3, 28).set_index("term").loc["lonely"]
    assert s["zscore"] < 1  # was 3.3 with a 0.5 floor


def test_flickering_google_trends_series_is_ignored():
    from trendscope.ml import score

    cfg = {"recent_days": 3, "baseline_days": 28, "min_recent_docs": 0,
           "source_overrides": {"google_trends": {"recent_days": 7, "min_level": 20, "min_nonzero_share": 0.7}}}
    gt = lambda term, vals: _series(term, vals, source="google_trends").assign(docs=np.nan)  # noqa: E731
    sig = pd.concat([gt("flickerzz", [0] * 24 + [0, 100, 0, 73, 0, 81, 0]),
                     gt("risingzz", [0] * 24 + [0, 0, 40, 55, 60, 70, 80]),
                     gt("steadyzz", [50] * 31)])
    scores, _ = score.compute_scores(sig, AS_OF, cfg)
    assert "risingzz" in set(scores["term"]) and "flickerzz" not in set(scores["term"])


def test_term_that_dropped_back_on_its_latest_day_is_cooling():
    up = _series("up", [10] * 28 + [20, 40, 80])
    past = _series("past", [10] * 28 + [40, 90, 20])
    s = scoring.score_series(pd.concat([up, past]), AS_OF, 3, 28).set_index("term")
    assert not s.loc["up", "cooling"] and s.loc["past", "cooling"]
    board = scoring.leaderboard(s.reset_index())
    assert dict(zip(board["term"], board["cooling"], strict=True)) == {"up": False, "past": True}


def test_watchlist_article_added_recently_is_not_a_fake_riser():
    old = _series("labubu", [100] * 31, source="wikipedia").assign(docs=np.nan)
    added = _series("matcha", [1300] * 10, source="wikipedia").assign(docs=np.nan)  # no rows before day 21
    s = scoring.score_series(pd.concat([old, added]), AS_OF, 3, 28).set_index("term")
    assert abs(s.loc["matcha", "velocity"]) < 1e-9 and abs(s.loc["matcha", "baseline_mean"] - 1300) < 1e-9


def test_watchlist_day_not_fetched_yet_is_not_cooling():
    old = _series("labubu", [100] * 31, source="wikipedia").assign(docs=np.nan)
    up = _series("matcha", [100] * 29 + [300, 400], source="wikipedia").assign(docs=np.nan)
    up = up[up["date"] != AS_OF]  # latest day missing for this article only
    s = scoring.score_series(pd.concat([old, up]), AS_OF, 3, 28).set_index("term")
    assert not s.loc["matcha", "cooling"]


def test_fragments_of_one_phrase_collapse_into_one_row():
    from trendscope.ml import score

    board = pd.DataFrame({"term": ["pinterest sees", "sees character", "labubu", "matcha"],
                          "trend_score": [90.0, 88.0, 50.0, 40.0]})
    hits = {"pinterest sees": list(range(30)), "sees character": list(range(2, 30)),
            "labubu": list(range(25, 45)), "matcha": []}  # matcha: Wikipedia, no posts
    out = score.merge_fragments(board, hits).set_index("term")
    assert list(out.index) == ["pinterest sees", "labubu", "matcha"]
    assert out.loc["pinterest sees", "variants"] == ["sees character"]


def test_spelling_variants_across_sources_agree_as_one_term():
    rows = pd.DataFrame({
        "term": ["in this town", "inthistown", "labubus", "labubu"],
        "source": ["youtube", "bluesky", "bluesky", "google_trends"], "category": "c",
        "emergence_score": [60.0, 40.0, 50.0, 30.0], "velocity": 3.0, "zscore": 6.0,
        "recent_docs": [20, 15, 20, None], "is_new": False})
    board = scoring.leaderboard(rows).set_index("term")
    assert set(board.index) == {"in this town", "labubus"}
    assert board.loc["in this town", "sources"] == ["bluesky", "youtube"]
    assert board.loc["in this town", "n_sources_agree"] == 2


def test_g2_is_significant_for_a_real_jump_but_not_one_extra_post():
    n = 31
    days = [AS_OF - timedelta(days=n - 1 - i) for i in range(n)]
    busy = pd.DataFrame({"date": days, "source": "youtube", "category": "c", "term": "busy",
                         "value": 1000 * 40 / 40, "docs": 40})  # 40 posts/day in this category
    jump = pd.DataFrame({"date": days[-3:], "source": "youtube", "category": "c", "term": "jump",
                         "value": [1000 * 4 / 40] * 3, "docs": 4})   # 0 before, 4/day now
    blip = pd.DataFrame({"date": days[::5], "source": "youtube", "category": "c", "term": "blip",
                         "value": 1000 * 1 / 40, "docs": 1})         # 1 post every 5 days
    s = scoring.score_series(pd.concat([busy, jump, blip]), AS_OF, 3, 28).set_index("term")
    assert s.loc["jump", "g2"] > 10.8
    assert abs(s.loc["blip", "g2"]) < 10.8
    assert abs(scoring.signed_g2(50, 6000, 20, 56000) - 153.85) < 0.1


def test_google_trends_confirm_uses_the_scoring_filters():
    from trendscope.ml import score

    gt = pd.DataFrame({"term": ["loud", "quiet"], "source": "google_trends", "zscore": [3.0, 3.0],
                       "recent_mean": [50.0, 5.0], "recent_nonzero": [1.0, 1.0]})
    kept = score._source_filters(gt, {"google_trends": {"min_level": 20}})
    assert kept["term"].tolist() == ["loud"]
