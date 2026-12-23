"""Top-N list sources (absent = unknown, not 0) and one row per story. Synthetic data only."""
from datetime import date, timedelta

import pandas as pd

from trendscope.ml import score, scoring

AS_OF = date(2026, 12, 31)
LISTS = {"observed_only": scoring.LIST_SOURCES}


def _sig(rows: dict[str, dict[int, float]], source="mastodon"):
    """term -> {days ago: value}"""
    out = [(AS_OF - timedelta(days=ago), source, "c", term, float(v), int(v))
           for term, days in rows.items() for ago, v in days.items()]
    return pd.DataFrame(out, columns=["date", "source", "category", "term", "value", "docs"])


ALWAYS = {f"filler{i}": {d: 30 for d in range(31)} for i in range(5)}


def test_newcomer_to_a_top_list_is_not_scored_as_a_rise_from_zero():
    sig = _sig({**ALWAYS, "frankievalli": {0: 91, 1: 85}})
    before = scoring.score_series(sig, AS_OF).set_index("term")
    assert before.loc["frankievalli", "zscore"] > 10  # the bug: unlisted days counted as 0
    assert "frankievalli" not in set(scoring.score_series(sig, AS_OF, **LISTS)["term"])


def test_listed_term_that_really_grows_is_still_scored():
    sig = _sig({**ALWAYS, "climber": {**{d: 20 for d in range(3, 20)}, 0: 90, 1: 80, 2: 70}})
    out = scoring.score_series(sig, AS_OF, **LISTS).set_index("term")
    assert out.loc["climber", "velocity"] > 1.5 and out.loc["climber", "baseline_days_n"] == 17


def test_weekly_tag_is_compared_with_its_earlier_weeks():
    weekly = {d: 500 if d % 7 == 1 else 10 for d in range(24)}
    out = scoring.score_series(_sig({**ALWAYS, "silentsunday": weekly}), AS_OF, **LISTS)
    board = scoring.leaderboard(out, min_g2=10.83)
    assert "silentsunday" in set(out["term"]) and (board.empty or "silentsunday" not in set(board["term"]))


def test_other_sources_still_read_a_missing_day_as_zero():
    sig = _sig({**ALWAYS, "kirby": {0: 17, 1: 15}}, source="bluesky")
    assert "kirby" in set(scoring.score_series(sig, AS_OF, **LISTS)["term"])


def test_list_args_follow_the_switch():
    assert scoring.list_args({}) == {} and scoring.list_args({"list_sources": {"enabled": False}}) == {}
    a = scoring.list_args({"list_sources": {"enabled": True, "sources": ["mastodon"], "min_baseline_days": 9}})
    assert a == {"observed_only": frozenset({"mastodon"}), "min_observed_days": 9}


ON = {"enabled": True, "min_shared": 0.6, "min_own": 0.4}


def _board(*terms):
    return pd.DataFrame({"term": terms, "trend_score": range(100, 100 - len(terms), -1)})


def test_terms_about_one_story_share_a_row():
    hits = {"golmaal movie": list(range(10)), "golmaal review": list(range(4, 14)), "reaction": list(range(8, 18)),
            "kirby": list(range(50, 60))}
    b = _board("golmaal movie", "golmaal review", "reaction", "kirby")
    assert len(score.merge_fragments(b, hits)) == 4  # none is 80% inside another
    out = score.merge_fragments(b, hits, ON).set_index("term")
    # "reaction" shares 60% with "golmaal review" only: it joins through that member
    assert out["variants"].to_dict() == {"golmaal movie": ["golmaal review", "reaction"], "kirby": []}


def test_broad_term_is_not_swallowed_by_a_narrow_one_and_off_means_off():
    hits = {"opus": list(range(13)), "anthropic": list(range(3, 48))}  # 10 of 13 opus posts say anthropic
    b = _board("opus", "anthropic")
    assert len(score.merge_fragments(b, hits, ON)) == 2
    near = {"a": list(range(10)), "b": list(range(3, 13))}
    assert len(score.merge_fragments(_board("a", "b"), near, {**ON, "enabled": False})) == 2
