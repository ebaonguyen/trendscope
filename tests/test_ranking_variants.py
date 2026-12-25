"""The transforms behind experiments/specs/ranking_*.yaml, on tiny frames."""
import numpy as np
import pandas as pd

from experiments.variants import ranking
from trendscope.ml import scoring


def _scores(**cols) -> pd.DataFrame:
    base = {"source": "bluesky", "zscore": 10.0, "velocity": 3.0, "accel": 1.0, "recent_docs": 30, "recent_mean": 5.0,
            "g2": 100.0, "is_new": False}
    n = max(len(v) for v in cols.values())
    df = pd.DataFrame({k: cols.get(k, [v] * n) for k, v in base.items()} | {"term": cols["term"]})
    return pd.concat([df, scoring._emergence_parts(df)], axis=1)


def _e(df):
    return df.set_index("term")["emergence_score"]


def test_counts_z_only_lowers_terms_whose_counts_dont_back_the_z():
    s = _scores(term=["thin", "solid", "views"], g2=[16.0, 100.0, np.nan], source=["bluesky", "bluesky", "wikipedia"])
    before, after = _e(s), _e(ranking.counts_z(s, None, None, {}))
    assert after["thin"] < before["thin"]           # sqrt(16) = 4 standard errors, not 10
    assert after["solid"] == before["solid"]        # sqrt(100) = 10
    assert after["views"] == before["views"]        # no counts: keeps its z


def test_no_novelty_drops_the_bonus():
    s = _scores(term=["a", "b"], is_new=[True, False])
    after = _e(ranking.no_novelty(s, None, None, {}))
    assert _e(s)["a"] > _e(s)["b"] and after["a"] == after["b"]


def test_rarity_scales_only_everyday_single_words_from_posts():
    s = _scores(term=["yarn", "deepseek", "yarn shop", "matcha", "music"],
                source=["bluesky", "bluesky", "bluesky", "google_trends", "wikipedia"])
    before, after = _e(s), _e(ranking.rarity_50(s, None, None, {}))
    assert 0.5 * before["yarn"] <= after["yarn"] < before["yarn"]
    for t in ("deepseek", "yarn shop", "matcha", "music"):
        assert after[t] == before[t]


def test_rarity_never_drops_a_term_below_the_board_gate():
    s = _scores(term=["music"]).assign(emergence_score=[12.0])
    assert _e(ranking.rarity_50(s, None, None, {}))["music"] == 10.0
