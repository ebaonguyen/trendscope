"""Ranking variants for experiments/specs/ranking_2026_12.yaml. Production scoring is untouched.

Each rebuilds emergence_score from the stored parts (scoring._emergence_parts), so gates, sources and
day-by-day inputs stay exactly the same and only the order (and min_score) can change.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from trendscope.ml import quality, scoring


def _rescore(scores: pd.DataFrame) -> pd.DataFrame:
    base = scores["score_z"] + scores["score_velocity"] + scores["score_accel"]
    return scores.assign(emergence_score=(100 * base * scores["support_mult"] * scores["novelty_mult"]).round(2))


def _counts_z(scores: pd.DataFrame) -> pd.DataFrame:
    """sqrt(G2) is itself a z-score (likelihood ratio, chi2 with 1 df), so it fits the same 0-10 scale."""
    z = np.sqrt(scores["g2"].clip(lower=0)).where(scores["g2"].notna(), scores["zscore"])
    return scores.assign(score_z=scoring.WEIGHTS["z"] * z.clip(0, 10) / 10)


def no_novelty(scores, sig, as_of, cfg):
    return _rescore(scores.assign(novelty_mult=1.0))


def counts_z(scores, sig, as_of, cfg):
    return _rescore(_counts_z(scores))


def counts_z_no_novelty(scores, sig, as_of, cfg):
    return _rescore(_counts_z(scores).assign(novelty_mult=1.0))


POST_SOURCES = {"bluesky", "youtube", "youtube_views", "hackernews"}
RARE, COMMON = 2.5, 4.0  # Zipf: 2.5 = scope.single_word_max_zipf; 4.0 = the common-word filter (quality.COMMON_ZIPF)


def _rarity(scores: pd.DataFrame, cut: float) -> pd.DataFrame:
    """Scale down one-word terms from post sources by how ordinary the word is in English: x1 up to Zipf 2.5
    ("deepseek" 0), falling linearly to x(1 - cut) at Zipf 4 ("yarn" 3.6). Phrases, the user's watchlist sources
    and hashtags wordfreq doesn't know keep their score. The floor keeps the board's members: a term that passed
    min_score before still does, so only the order changes.
    """
    zipf = scores["term"].map(lambda t: quality.zipf(t.replace("#", "")))
    one_word = ~scores["term"].str.strip().str.contains(" ") & scores["source"].isin(POST_SOURCES)
    mult = (1 - cut * ((zipf - RARE) / (COMMON - RARE)).clip(0, 1)).where(one_word, 1.0)
    e = scores["emergence_score"]
    return scores.assign(emergence_score=np.where(e >= 10, np.maximum(e * mult, 10.0), e * mult).round(2))


def rarity_25(scores, sig, as_of, cfg):
    return _rarity(scores, 0.25)


def rarity_50(scores, sig, as_of, cfg):
    return _rarity(scores, 0.50)


def rarity_50_counts(scores, sig, as_of, cfg):
    return _rarity(counts_z_no_novelty(scores, sig, as_of, cfg), 0.50)
