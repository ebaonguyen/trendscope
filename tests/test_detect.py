from datetime import date, timedelta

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
        "recent_docs": [20, 19, 80], "is_new": False, "anomaly": False,
    })
    board = scoring.leaderboard(rows)
    assert "dubai chocolate" in set(board["term"])
    assert "dubai" not in set(board["term"])
    assert "chocolate" in set(board["term"])  # mostly used elsewhere, so it stays
