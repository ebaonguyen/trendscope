"""Emergence scoring.

For every (source, category, term) series we compare a short recent window to a
longer baseline window right before it:

  velocity  = log2((recent_mean + e) / (baseline_mean + e))     how fast it grew
  zscore    = (recent_mean - baseline_mean) / baseline_std       how unusual that is
  accel     = slope of the recent window                          still speeding up?
  novelty   = first seen inside the recent window + a few days    brand-new term
  cooling   = the latest day gave back over half the rise          already past its peak

An IsolationForest over those features flags statistical outliers, and the
final emergence_score blends them, weighted by how much support (docs) the term has.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from ..config import BUZZ_CHART_SOURCES, CHART_SOURCES

EPS = 1.0
MIN_BASELINE_DAYS = 7    # days a source must have collected inside the baseline window to be scored
COVERED_SHARE = 0.25     # a day counts as collected if the source has >= 25% of its usual rows that day
# Sources that fetch a fixed list of series: a missing day means "not fetched", never 0
# (e.g. an article added to the watchlist last week has no rows before then).
WATCHLIST_SOURCES = {"wikipedia", "google_trends", "gdelt"}
WEIGHTS = {"z": 0.45, "velocity": 0.35, "accel": 0.10, "anomaly": 0.10}  # emergence_score blend
IFOREST_CONTAMINATION = 0.05


def _dense(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Pivot to a dense day x series grid, filling missing days with 0."""
    days = pd.date_range(start, end, freq="D").date
    wide = df.pivot_table(index="date", columns="series", values="value", aggfunc="sum")
    return wide.reindex(days).fillna(0.0)


def _covered(df: pd.DataFrame, days) -> pd.DataFrame:
    """day x source: True where the source actually collected that day.

    A missing term on a collected day really is 0, but a day the source wasn't running
    (before it started, an outage) is unknown. Counting those as 0 drags the baseline
    down and makes everything look like it's rising.
    """
    rows = df.groupby(["date", "source"]).size().unstack(fill_value=0).reindex(days, fill_value=0)
    typical = rows.where(rows > 0).median()
    return rows >= COVERED_SHARE * typical


def _count_floor(df: pd.DataFrame, series: pd.Index, b_mean: pd.Series) -> pd.Series:
    """Poisson noise floor for text shares: one post is worth `unit` (= 1000 / posts that day).

    With a baseline of ~0 posts, the empirical std is ~0 and a single new post would look like a
    huge z-score. Floor the std at what counting noise alone gives, assuming at least 1 post/day.
    """
    if "docs" not in df:
        return pd.Series(0.0, index=series)
    d = df[df["docs"] > 0]
    unit = (d["value"] / d["docs"]).groupby(d["series"]).median().reindex(series)
    lam = (b_mean / unit).clip(lower=1.0)
    return (unit * np.sqrt(lam)).fillna(0.0)


def score_series(
    df: pd.DataFrame,
    as_of: date,
    recent_days: int = 3,
    baseline_days: int = 28,
    min_recent_docs: int = 0,
) -> pd.DataFrame:
    """df needs: date, source, category, term, value (+ optional docs). One row per series out."""
    if df.empty:
        return pd.DataFrame()
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df["series"] = df["source"] + "|" + df["category"] + "|" + df["term"]
    recent_start = as_of - timedelta(days=recent_days - 1)
    base_start = recent_start - timedelta(days=baseline_days)
    window = df[(df["date"] >= base_start) & (df["date"] <= as_of)]
    if window.empty:
        return pd.DataFrame()

    grid = _dense(window, base_start, as_of)
    covered = _covered(window, grid.index)
    src_of = pd.Series(grid.columns.str.split("|").str[0], index=grid.columns)
    mask = covered[src_of.values].set_axis(grid.columns, axis=1)
    fetched = src_of.isin(WATCHLIST_SOURCES)
    if fetched.any():
        has_row = window.pivot_table(index="date", columns="series", values="value", aggfunc="size")
        has_row = has_row.reindex(index=grid.index, columns=grid.columns[fetched.values]).notna()
        mask.loc[:, fetched.values] = has_row
    grid = grid.where(mask)  # uncollected days -> NaN
    is_recent = grid.index >= recent_start
    recent, base = grid.loc[is_recent], grid.loc[~is_recent]
    thin = base.notna().sum() < MIN_BASELINE_DAYS  # not enough real history to know "normal"
    grid, recent, base = grid.loc[:, ~thin], recent.loc[:, ~thin], base.loc[:, ~thin]
    if grid.empty:
        return pd.DataFrame()

    r_mean, b_mean = recent.mean(), base.mean()
    # Floor each series' std (at 0.5, 5% of its own baseline level, or text counting noise) so a
    # flat or all-zero baseline doesn't produce infinite z-scores.
    floor = np.maximum(np.maximum(0.05 * b_mean, 0.5), _count_floor(window, grid.columns, b_mean))
    b_std = np.maximum(base.std(ddof=0), floor)
    seen = recent  # NaN on days not collected, so they don't read as a drop to 0
    recent = recent.fillna(0.0)
    x = np.arange(len(recent))
    accel = pd.Series(np.polyfit(x, recent.values, 1)[0], index=grid.columns) if len(recent) > 1 else 0.0

    first_seen = df[df["value"] > 0].groupby("series")["date"].min()
    out = pd.DataFrame({
        "recent_mean": r_mean,
        "baseline_mean": b_mean,
        "baseline_std": b_std,
        "velocity": np.log2((r_mean + EPS) / (b_mean + EPS)),
        "zscore": (r_mean - b_mean) / b_std,
        "accel": accel,
        "recent_nonzero": (seen > 0).sum() / seen.notna().sum().clip(lower=1),
        # Latest day already gave back over half the rise: in the backtest these held up a week
        # later ~25% of the time vs ~40% for the rest (on HN, Bluesky and Wikipedia: 0-10%).
        "cooling": (seen.ffill().iloc[-1] < b_mean + 0.5 * (seen.max() - b_mean)) & (seen.max() > b_mean),
        "first_seen": first_seen.reindex(grid.columns),
    })
    if "docs" in df:
        docs = window[window["date"] >= recent_start].groupby("series")["docs"].sum()
        out["recent_docs"] = docs.reindex(out.index).fillna(0).astype(int)
        out["g2"] = _log_likelihood(window, grid, recent_start).reindex(out.index)
    else:
        out["recent_docs"] = np.nan
        out["g2"] = np.nan
    out = out.reset_index(names="series")
    out[["source", "category", "term"]] = out["series"].str.split("|", n=2, expand=True)
    out["is_new"] = pd.to_datetime(out["first_seen"]).dt.date >= (recent_start - timedelta(days=7))
    if "docs" in df and min_recent_docs:
        out = out[out["recent_docs"] >= min_recent_docs]
    out = out[out["recent_mean"] > 0]
    if out.empty:
        return out

    out["anomaly"] = _isolation_flags(out)
    out["emergence_score"] = _emergence(out)
    out["as_of"] = as_of
    return out.drop(columns="series").sort_values("emergence_score", ascending=False)


def _log_likelihood(window: pd.DataFrame, grid: pd.DataFrame, recent_start: date) -> pd.Series:
    """Signed Dunning log-likelihood (G2) of a term's posts now vs its baseline, per series.

    Compares counts, not shares: k of n posts mentioned it recently vs k0 of n0 before. Unlike a
    z-score on daily shares it knows that 5 of 200 posts is far less certain than 50 of 2,000,
    so small samples (YouTube's ~40 posts/category/day) and big ones meet the same standard.
    G2 >= 10.8 is p < 0.001. Positive = more common now, negative = less.
    grid: day x series shares, NaN on days not collected.
    """
    w = window[window["docs"] > 0]
    if w.empty:
        return pd.Series(np.nan, index=grid.columns)
    group = w["source"] + "|" + w["category"]
    # value = 1000 * docs / posts that day, so any row gives that day's post count
    day_posts = (1000 * w["docs"] / w["value"]).groupby([w["date"], group]).median().unstack()
    day_posts = day_posts.reindex(grid.index).fillna(0.0)
    col_group = grid.columns.str.split("|", n=2).str[:2].str.join("|")  # series = source|category|term
    codes = day_posts.columns.get_indexer(col_group)
    posts = np.where(codes >= 0, day_posts.to_numpy()[:, np.maximum(codes, 0)], 0.0)
    vals = grid.to_numpy()
    seen = ~np.isnan(vals)
    docs = np.nan_to_num(vals) * posts / 1000
    posts = posts * seen
    now = grid.index >= recent_start
    return pd.Series(signed_g2(docs[now].sum(0), posts[now].sum(0), docs[~now].sum(0), posts[~now].sum(0)),
                     index=grid.columns)


def signed_g2(k1, n1, k0, n0) -> np.ndarray:
    """Dunning G2 for k1 of n1 now vs k0 of n0 before (scalars or arrays), signed by direction."""
    k1, n1, k0, n0 = (np.asarray(x, float) for x in (k1, n1, k0, n0))
    n = np.maximum(n1 + n0, 1e-9)
    e1, e0 = n1 * (k1 + k0) / n, n0 * (k1 + k0) / n
    with np.errstate(divide="ignore", invalid="ignore"):
        g2 = 2 * (np.where(k1 > 0, k1 * np.log(k1 / e1), 0.0) + np.where(k0 > 0, k0 * np.log(k0 / e0), 0.0))
    up = k1 * np.maximum(n0, 1e-9) >= k0 * np.maximum(n1, 1e-9)
    return np.where(up, g2, -g2)


def _isolation_flags(df: pd.DataFrame) -> pd.Series:
    feats = df[["velocity", "zscore", "accel"]].assign(
        log_recent=np.log1p(df["recent_mean"]), log_base=np.log1p(df["baseline_mean"])
    ).replace([np.inf, -np.inf], 0).fillna(0)
    if len(feats) < 20:
        return pd.Series(False, index=df.index)
    iso = IsolationForest(n_estimators=200, contamination=IFOREST_CONTAMINATION, random_state=42)
    is_outlier = iso.fit_predict(feats) == -1
    # Only upward outliers count as emerging; a crash is also an outlier.
    return pd.Series(is_outlier & (df["velocity"] > 0).values, index=df.index)


def _emergence(df: pd.DataFrame) -> pd.Series:
    z = df["zscore"].clip(0, 10) / 10
    v = df["velocity"].clip(0, 5) / 5
    a = (df["accel"] > 0).astype(float)
    support = np.log1p(df["recent_docs"].fillna(df["recent_mean"]))
    support = support / support.max() if support.max() > 0 else support
    w = WEIGHTS
    base = w["z"] * z + w["velocity"] * v + w["accel"] * a + w["anomaly"] * df["anomaly"].astype(float)
    return (100 * base * (0.5 + 0.5 * support) * np.where(df["is_new"], 1.15, 1.0)).round(2)


def leaderboard(scores: pd.DataFrame, top_k: int = 50, min_score: float = 10.0, per_source: int = 5,
                min_zscore: float = 1.5, min_velocity: float = 0.32, strong_velocity: float = 0.58,
                strong_min_zscore: float = 0.75, max_per_category: int = 12, min_g2: float = 0.0) -> pd.DataFrame:
    """Collapse per-source scores into one row per term, rewarding cross-source agreement.

    Only clearly rising series qualify (z-score, growth and score thresholds), so the board is
    never padded with weak signals. Noisy, high-volume sources (social posts) naturally out-score
    steadier ones (pageviews), so each source's top `per_source` qualifying terms are kept, and
    no category gets more than `max_per_category` terms.
    """
    if scores.empty:
        return scores
    clear = (scores["zscore"] >= min_zscore) & (scores["velocity"] >= min_velocity)
    strong = (scores["zscore"] >= strong_min_zscore) & (scores["velocity"] >= strong_velocity)
    significant = scores["g2"].isna() | (scores["g2"] >= min_g2) if "g2" in scores else True
    s = scores[(scores["emergence_score"] >= min_score) & (clear | strong) & significant]
    if s.empty:
        return s
    # Same term in another spelling across sources ("labubus", "#labubu", "in this town" /
    # "inthistown") counts as one, so the sources can agree with each other.
    s = s.assign(key=s["term"].map(term_key))
    agg = (s.sort_values("emergence_score", ascending=False)
           .groupby("key")
           .agg(term=("term", "first"),
                category=("category", "first"),
                best_score=("emergence_score", "max"),
                sources=("source", lambda x: sorted(set(x))),
                velocity=("velocity", "max"),
                zscore=("zscore", "max"),
                recent_docs=("recent_docs", "max"),
                is_new=("is_new", "max"),
                anomaly=("anomaly", "max"),
                **({"cooling": ("cooling", "first")} if "cooling" in s else {}))
           .reset_index())
    agree = s[s["zscore"] > 2].groupby("key")["source"].nunique()
    agg["n_sources_agree"] = agg["key"].map(agree).fillna(0).astype(int)
    agg["trend_score"] = (agg["best_score"] * (1 + 0.25 * (agg["n_sources_agree"] - 1).clip(lower=0))).round(2)
    agg = _drop_subsumed(agg.sort_values("trend_score", ascending=False))
    agg = agg.groupby("category", group_keys=False).head(max_per_category)
    keep = set(agg["key"].head(top_k))
    for _, g in s.sort_values("emergence_score", ascending=False).groupby("source"):
        keep |= set(g["key"].head(per_source)) & set(agg["key"])
    return agg[agg["key"].isin(keep)].drop(columns="key").reset_index(drop=True)


def term_key(term: str) -> str:
    """Spelling-insensitive key: no '#', no spaces, singular ("blind boxes" -> "blindbox")."""
    from .quality import _singular

    return _singular("".join(term.lstrip("#").split()))


# Sources that measure people acting (searching, reading, playing, listening, buying) rather than
# talking. Social mentions alone are buzz, not evidence of demand.
DEMAND_SOURCES = {"google_trends", "wikipedia", "steam_players", "steam_charts", "twitch_viewers",
                  "roblox_players", *(set(CHART_SOURCES) - set(BUZZ_CHART_SOURCES))}
CHAIN_SHARE = 0.5  # a term whose recent mentions are mostly chain posts is a chain-post trend


def label_trends(board: pd.DataFrame, chain_share: pd.Series) -> pd.DataFrame:
    """Add `format` (chain_post or post) and `evidence` (demand, demand + buzz, buzz only).

    chain_share: term -> share of its recent social mentions that came from chain posts.
    A Google Trends confirmation counts as demand.
    """
    if board.empty:
        return board.assign(format=pd.Series(dtype=str), evidence=pd.Series(dtype=str))
    share = board["term"].map(chain_share).fillna(0.0)
    demand = board["sources"].map(lambda xs: bool(set(xs) & DEMAND_SOURCES))
    if "gt_confirmed" in board:
        demand |= board["gt_confirmed"].fillna(False).astype(bool)
    buzz = board["sources"].map(lambda xs: bool(set(xs) - DEMAND_SOURCES))
    return board.assign(
        format=np.where(share >= CHAIN_SHARE, "chain_post", "post"),
        evidence=np.select([demand & buzz, demand], ["demand + buzz", "demand"], "buzz only"),
    )


def _drop_subsumed(df: pd.DataFrame, share: float = 0.6) -> pd.DataFrame:
    """Prefer phrases over their parts: drop 'dubai' when most of its posts say 'dubai chocolate'.

    Also drops the weaker of two near-duplicate phrases with almost the same score.
    """
    docs = df.set_index("term")["recent_docs"].fillna(0).to_dict()
    phrases = [t for t in df["term"] if " " in t]
    drop = set()
    for ph in phrases:
        for word in ph.split():
            if word in docs and docs[word] > 0 and docs[ph] >= share * docs[word]:
                drop.add(word)
    keep, seen = [], []
    for row in df.itertuples():
        if row.term in drop:
            continue
        words = set(row.term.split())
        if any((words < s or s < words) and abs(sc - row.trend_score) / max(sc, 1) < 0.05 for s, sc in seen):
            continue
        keep.append(row.Index)
        seen.append((words, row.trend_score))
    return df.loc[keep]
