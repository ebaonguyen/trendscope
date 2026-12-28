"""Emergence scoring.

For every (source, category, term) series we compare a short recent window to a
longer baseline window right before it:

  velocity  = log2((recent_mean + e) / (baseline_mean + e))     how fast it grew
  zscore    = (recent_mean - baseline_mean) / baseline_std       how unusual that is
  accel     = slope of the recent window                          still speeding up?
  novelty   = first seen inside the recent window + a few days    brand-new term
  cooling   = the latest day gave back over half the rise          already past its peak

The final emergence_score blends them, weighted by how much support (docs) the term has.

Pageview-like level sources (`level_scoring` in config, Wikipedia by default) replace the z-score with a
robust z on log views: (mean of ln(1+x) now - median before) / max(1.4826 MAD, min_log_spread, 1/sqrt(level)).
See docs/scoring-methodology.md for why (near-zero baselines gave z-scores in the tens of thousands).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

from ..config import BUZZ_CHART_SOURCES, CHART_SOURCES, ROOT

EPS = 1.0
MIN_BASELINE_DAYS = 7    # days a source must have collected inside the baseline window to be scored
MIN_OBSERVED_DAYS = 14   # the same for LIST_SOURCES: every weekday twice, since tags and games peak weekly
COVERED_SHARE = 0.25     # a day counts as collected if the source has >= 25% of its usual rows that day
# Sources that fetch a fixed list of series: a missing day means "not fetched", never 0
# (e.g. an article added to the watchlist last week has no rows before then).
WATCHLIST_SOURCES = {"wikipedia", "google_trends", "gdelt"}
# Sources that only report the day's top N (trending tags and searches, store and media charts, most-played
# games). A missing day means "not in the list", not 0: scoring it as 0 makes every newcomer an explosion.
# imgflip is no longer collected; it stays here so old data replays the same way.
LIST_SOURCES = {"imgflip", "steam_players", "steam_charts", "twitch_viewers", "roblox_players",
                *CHART_SOURCES}
# emergence_score blend. An IsolationForest outlier flag used to add 0.10; it was refit on each
# day's small batch, so it moved with whatever else was scored, and dropping it changed no board
# in the Nov 24 - Dec 16 backtest.
WEIGHTS = {"z": 0.45, "velocity": 0.35, "accel": 0.10}
MIN_LOG_SPREAD = 0.10  # ~10% day-to-day noise: the 25th percentile of watchlist articles' log-view MAD (Dec 2026)


def list_args(cfg: dict) -> dict:
    """score_series kwargs for `detection.list_sources`; empty when switched off."""
    s = cfg.get("list_sources") or {}
    if not s.get("enabled"):
        return {}
    return {"observed_only": frozenset(s.get("sources", LIST_SOURCES)),
            "min_observed_days": s.get("min_baseline_days", MIN_OBSERVED_DAYS)}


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
    log_sources: frozenset[str] | set[str] = frozenset(),
    min_log_spread: float = MIN_LOG_SPREAD,
    observed_only: frozenset[str] | set[str] = frozenset(),
    min_observed_days: int = MIN_OBSERVED_DAYS,
) -> pd.DataFrame:
    """df needs: date, source, category, term, value (+ optional docs). One row per series out.

    log_sources: level sources (pageviews) whose z-score is the robust log z (`_log_zscore`) instead of
    (r - b) / std. Their `baseline_std` stays the plain std, for reference.
    observed_only: sources scored, like the watchlist ones, only on days a series has a row (LIST_SOURCES). A
    series then needs min_observed_days observed baseline days, so a newcomer to a top list isn't scored yet and
    a weekly peak (#caturday, weekend players) is compared with earlier weeks.
    """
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
    fetched = src_of.isin(WATCHLIST_SOURCES | set(observed_only))
    if fetched.any():
        has_row = window.pivot_table(index="date", columns="series", values="value", aggfunc="size")
        has_row = has_row.reindex(index=grid.index, columns=grid.columns[fetched.values]).notna()
        mask.loc[:, fetched.values] = has_row
    grid = grid.where(mask)  # uncollected days -> NaN
    is_recent = grid.index >= recent_start
    recent, base = grid.loc[is_recent], grid.loc[~is_recent]
    listed = src_of.isin(list(observed_only)) & ~src_of.isin(WATCHLIST_SOURCES)
    need = np.where(listed, min_observed_days, MIN_BASELINE_DAYS)
    thin = base.notna().sum() < need  # not enough real history to know "normal"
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
    zscore = (r_mean - b_mean) / b_std
    method = pd.Series("std", index=grid.columns)
    logged = grid.columns.str.split("|").str[0].isin(list(log_sources))  # grid lost its thin series above
    if logged.any():
        cols = grid.columns[logged]
        zscore[cols] = _log_zscore(seen[cols], base[cols], min_log_spread)
        method[cols] = "robust_log"
    window_sum = seen.sum()
    out = pd.DataFrame({
        "recent_mean": r_mean,
        "baseline_mean": b_mean,
        "baseline_std": b_std,
        "velocity": np.log2((r_mean + EPS) / (b_mean + EPS)),
        "zscore": zscore,
        "zscore_method": method,
        "abs_growth": r_mean - b_mean,  # in the series' own units: extra views/posts-per-1000 per day
        "accel": accel,
        "baseline_days_n": base.notna().sum(),
        # largest recent day / the window's total: 1/recent_days is an even rise, near 1 a one-day spike
        "spike_share": (seen.max() / window_sum).where(window_sum > 0),
        "recent_nonzero": (seen > 0).sum() / seen.notna().sum().clip(lower=1),
        # Latest day already gave back over half the rise: in the backtest these held up a week
        # later ~25% of the time vs ~40% for the rest (on HN, Bluesky and Wikipedia: 0-10%).
        "cooling": (seen.ffill().iloc[-1] < b_mean + 0.5 * (seen.max() - b_mean)) & (seen.max() > b_mean),
        "first_seen": first_seen.reindex(grid.columns),
    })
    if "docs" in df:
        docs = window[window["date"] >= recent_start].groupby("series")["docs"].sum()
        out["recent_docs"] = docs.reindex(out.index).fillna(0).astype(int)
        if "texts" in df:  # distinct texts per day, summed: copies made on the same day count once
            texts = window[window["date"] >= recent_start].groupby("series")["texts"].sum(min_count=1)
            out["text_share"] = (texts.reindex(out.index) / out["recent_docs"].replace(0, np.nan)).clip(upper=1)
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

    out = pd.concat([out, _emergence_parts(out)], axis=1)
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


def _log_zscore(recent: pd.DataFrame, base: pd.DataFrame, min_spread: float) -> pd.Series:
    """Robust z on log views, for pageview-like counts (day x series frames, NaN = not collected).

    Plain (r - b) / std fails on near-zero baselines: a page at 0-1 views/day has std ~0, so any visit
    pushes z into the thousands, and a page growing 1 -> 20 views/day outranks one growing 1,000 -> 10,000.
    On y = ln(1 + views) a change is a ratio, the median and MAD ignore one odd baseline day, and the
    spread is floored at the larger of
      * min_spread       typical day-to-day noise of a healthy page (10%), so a flat baseline isn't 0, and
      * 1/sqrt(level)    Poisson noise of a count: sd(ln X) ~ 1/sqrt(lambda); 1 view/day -> 0.71, 10,000 -> 0.01.
    So 1 -> 20 views/day gives z ~ 3.3 (a ratio of 10x, but on counts too small to be sure of), and
    1,000 -> 10,000 gives z ~ 23. Absolute growth is a separate column (`abs_growth`) and gate (`min_abs_growth`).
    """
    yb, yr = np.log1p(base.clip(lower=0)), np.log1p(recent.clip(lower=0))
    med = yb.median()
    mad = 1.4826 * yb.sub(med, axis=1).abs().median()
    poisson = 1 / np.sqrt(np.expm1(med).clip(lower=0) + 1)
    spread = np.maximum(np.maximum(mad.fillna(0), min_spread), poisson)
    return (yr.mean() - med) / spread


def _emergence_parts(df: pd.DataFrame) -> pd.DataFrame:
    """emergence_score and the parts it's built from, so the dashboard can show why a term scored what it did.

    E = 100 * (score_z + score_velocity + score_accel) * support_mult * novelty_mult, where
    score_z = 0.45 * clip(z, 0, 10) / 10, score_velocity = 0.35 * clip(v, 0, 5) / 5, score_accel = 0.10 if rising,
    support_mult = 0.5 + 0.5 * log1p(support) / max over the batch, novelty_mult = 1.15 if new.
    """
    w = WEIGHTS
    support = np.log1p(df["recent_docs"].fillna(df["recent_mean"]))
    support = support / support.max() if support.max() > 0 else support
    parts = pd.DataFrame({
        "score_z": w["z"] * df["zscore"].clip(0, 10) / 10,
        "score_velocity": w["velocity"] * df["velocity"].clip(0, 5) / 5,
        "score_accel": w["accel"] * (df["accel"] > 0).astype(float),
        "support_mult": 0.5 + 0.5 * support,
        "novelty_mult": np.where(df["is_new"], 1.15, 1.0),
    }, index=df.index)
    base = parts["score_z"] + parts["score_velocity"] + parts["score_accel"]
    parts["emergence_score"] = (100 * base * parts["support_mult"] * parts["novelty_mult"]).round(2)
    return parts


def _emergence(df: pd.DataFrame) -> pd.Series:
    return _emergence_parts(df)["emergence_score"]


def fill_censored(top: pd.DataFrame) -> pd.DataFrame:
    """Top-N lists (Wikipedia's daily top 1000): a day an article is missing means "below that day's cutoff",
    not 0. Fill those days with the cutoff (the smallest value listed that day), an upper bound on the true
    value, so the baseline is never understated and growth is a lower bound. Days with no list at all stay
    missing. Adds `censored` (True on filled rows).
    """
    if top.empty:
        return top.assign(censored=pd.Series(dtype=bool))
    cutoff = top.groupby("date")["value"].min()
    keys = top[["source", "category", "term"]].drop_duplicates()
    grid = keys.merge(pd.DataFrame({"date": cutoff.index}), how="cross")
    out = grid.merge(top, on=["source", "category", "term", "date"], how="left")
    out["censored"] = out["value"].isna()
    out["value"] = out["value"].fillna(out["date"].map(cutoff))
    return out


# Sources that share their underlying content or audience count once when they agree: YouTube posts and
# YouTube views are the same videos, Bluesky's trending list is computed from Bluesky posts, Steam's charts
# and player counts are the same store. A source not listed is its own family.
# Bluesky was removed in Dec 2026; its handling stays so the frozen Dec 20 baseline still replays (here and in quality.py).
SOURCE_FAMILIES = {
    "youtube": "youtube", "youtube_views": "youtube",
    "bluesky": "bluesky", "bluesky_trending": "bluesky",
    "steam_players": "steam", "steam_charts": "steam",
    "wikipedia": "wikipedia", "wikipedia_top": "wikipedia",
    "google_trends": "google_search", "google_trending": "google_search",
}


def family(source: str) -> str:
    return SOURCE_FAMILIES.get(source, source)


def leaderboard(scores: pd.DataFrame, top_k: int = 50, min_score: float = 10.0, per_source: int = 5,
                min_zscore: float = 1.5, min_velocity: float = 0.32, strong_velocity: float = 0.58,
                strong_min_zscore: float = 0.75, max_per_category: int = 12, min_g2: float = 0.0,
                confirm_by: str = "families", confirm_min_zscore: float = 2.0) -> pd.DataFrame:
    """Collapse per-source scores into one row per term, rewarding cross-source agreement.

    Only clearly rising series qualify (z-score, growth and score thresholds), so the board is
    never padded with weak signals. Noisy, high-volume sources (social posts) naturally out-score
    steadier ones (pageviews), so each source's top `per_source` qualifying terms are kept, and
    no category gets more than `max_per_category` terms.

    Agreement: a qualifying series with z > confirm_min_zscore confirms its term. confirm_by "families"
    counts independent source families (SOURCE_FAMILIES: youtube + youtube_views count once); "sources"
    is the old count of distinct sources. `confirmed_by` says which series agreed and how they matched
    (direct = same term, normalized = same term after normalize_term, alias = config/aliases.txt).
    Series with a `rejected_reason` (quality.flag_generic_terms) never qualify.
    """
    if scores.empty:
        return scores
    if "rejected_reason" in scores:
        scores = scores[scores["rejected_reason"].isna()]
    clear = (scores["zscore"] >= min_zscore) & (scores["velocity"] >= min_velocity)
    strong = (scores["zscore"] >= strong_min_zscore) & (scores["velocity"] >= strong_velocity)
    significant = scores["g2"].isna() | (scores["g2"] >= min_g2) if "g2" in scores else True
    s = scores[(scores["emergence_score"] >= min_score) & (clear | strong) & significant]
    if s.empty:
        return s
    # Same term in another spelling across sources ("labubus", "#labubu", "in this town" /
    # "inthistown", "Nothing (company)" / "nothing") counts as one, so the sources can agree with each other.
    s = s.assign(key=s["term"].map(match_key), family=s["source"].map(family))
    s = s.sort_values("emergence_score", ascending=False)
    extra = {c: (c, "first") for c in EXPLAIN_COLS if c in s}
    agg = (s.groupby("key", sort=False)
           .agg(term=("term", "first"),
                category=("category", "first"),
                best_score=("emergence_score", "max"),
                sources=("source", lambda x: sorted(set(x))),
                velocity=("velocity", "max"),
                zscore=("zscore", "max"),
                recent_docs=("recent_docs", "max"),
                is_new=("is_new", "max"),
                top_source=("source", "first"),
                **({"cooling": ("cooling", "first")} if "cooling" in s else {}),
                **extra)
           .reset_index())
    agreeing = s[s["zscore"] > confirm_min_zscore]
    by = "family" if confirm_by == "families" else "source"
    agree = agreeing.groupby("key")[by].nunique()
    agg["n_sources_agree"] = agg["key"].map(agree).fillna(0).astype(int)
    agg["confirm_mult"] = 1 + 0.25 * (agg["n_sources_agree"] - 1).clip(lower=0)
    agg["trend_score"] = (agg["best_score"] * agg["confirm_mult"]).round(2)
    agg["confirmed_by"] = agg["key"].map(_confirmations(agreeing, agg.set_index("key")["term"])).map(
        lambda x: x if isinstance(x, list) else [])
    agg = _drop_subsumed(agg.sort_values("trend_score", ascending=False))
    agg = agg.groupby("category", group_keys=False).head(max_per_category)
    keep = set(agg["key"].head(top_k))
    for _, g in s.groupby("source"):
        keep |= set(g["key"].head(per_source)) & set(agg["key"])
    out = agg[agg["key"].isin(keep)].drop(columns="key").reset_index(drop=True)
    return add_confidence(out)


# Per-series components carried onto the board from the term's best series (for "why this score").
EXPLAIN_COLS = ("accel", "recent_mean", "baseline_mean", "abs_growth", "zscore_method", "g2", "spike_share",
                "baseline_days_n", "recent_nonzero", "score_z", "score_velocity", "score_accel", "support_mult",
                "novelty_mult")


def _confirmations(agreeing: pd.DataFrame, board_term: pd.Series) -> pd.Series:
    """key -> ["source: 'term' (match, z)"] for each agreeing series, best first."""
    if agreeing.empty:
        return pd.Series(dtype=object)
    out: dict[str, list[str]] = {}
    for r in agreeing.drop_duplicates(["key", "source"]).itertuples():
        main = board_term.get(r.key, r.term)
        how = "direct" if r.term == main else "normalized" if term_key(r.term) == term_key(main) else "alias"
        out.setdefault(r.key, []).append(f"{r.source}: '{r.term}' ({how}, z {r.zscore:.1f})")
    return pd.Series(out, dtype=object)


def add_confidence(board: pd.DataFrame) -> pd.DataFrame:
    """`confidence` (high / medium / low) and `confidence_notes`: how much the data behind a score can carry it.

    low:  a one-day spike (largest day > 2/3 of the window), under 14 days of baseline, or a post source with
          under 20 distinct accounts behind it
    high: confirmed by 2+ independent families, or a steady rise (every recent day non-zero, no day > half the
          window) on 21+ baseline days
    The label is shown next to the score; it doesn't change the ranking.
    """
    if board.empty:
        return board.assign(confidence=pd.Series(dtype=str), confidence_notes=pd.Series(dtype=object))
    levels, notes = [], []
    for r in board.to_dict("records"):
        why, low = [], False
        spike, days, docs = r.get("spike_share"), r.get("baseline_days_n"), r.get("recent_docs")
        if pd.notna(spike) and spike > 2 / 3:
            low = True
            why.append(f"one-day spike ({spike:.0%} of the window on one day)")
        if pd.notna(days) and days < 14:
            low = True
            why.append(f"short baseline ({int(days)} days)")
        if pd.notna(docs) and docs < 20:
            low = True
            why.append(f"few accounts ({int(docs)})")
        steady = (pd.notna(spike) and spike <= 0.5 and r.get("recent_nonzero", 0) >= 1
                  and pd.notna(days) and days >= 21)
        if r.get("n_sources_agree", 0) >= 2:
            why.append(f"confirmed by {r['n_sources_agree']} independent sources")
        if steady and not low:
            why.append("steady rise on a full baseline")
        levels.append("low" if low else "high" if r.get("n_sources_agree", 0) >= 2 or steady else "medium")
        notes.append(why)
    return board.assign(confidence=levels, confidence_notes=notes)


_NAME_TAG = re.compile(r"\s*\([^)]*\)\s*$")   # Wikipedia disambiguation: "Nothing (company)"
_BRACKETS = re.compile(r"\[[^\]]*\]")         # Roblox title tags: "[🏆] Rivals", "[UPD] ..."


def normalize_term(term: str) -> str:
    """Lowercase words of a name with formatting noise removed, for matching across sources.

    Strips Wikipedia disambiguation in parentheses, bracketed tags, emoji, trademark signs and punctuation,
    turns "&" into "and" and drops a leading "the": "Nothing (company)" -> "nothing",
    "[🏆] Rivals" -> "rivals", "The Game Awards" -> "game awards", "Brookhaven 🏡RP" -> "brookhaven rp".
    """
    t = unicodedata.normalize("NFKC", re.sub("[™®©℠]", "", str(term))).lower().strip()
    t = _BRACKETS.sub(" ", _NAME_TAG.sub("", t)).replace("&", " and ")
    t = "".join(c if (unicodedata.category(c)[0] in "LN" or c in "#+") else " " for c in t)
    words = t.split()
    if len(words) > 1 and words[0] == "the":
        words = words[1:]
    return " ".join(words)


def term_key(term: str) -> str:
    """Spelling-insensitive key: normalized, no '#', no spaces, singular ("blind boxes" -> "blindbox")."""
    from .quality import _singular

    return _singular("".join(normalize_term(term).replace("#", " ").split()))


@lru_cache
def aliases() -> dict[str, str]:
    """config/aliases.txt: names that mean the same thing ("gta 6 = gta vi"), key -> the group's first key."""
    path = ROOT / "config" / "aliases.txt"
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        names = [n.strip() for n in line.split("#", 1)[0].split("=") if n.strip()]
        if len(names) > 1:
            keys = [term_key(n) for n in names]
            for k in keys:
                out[k] = keys[0]
    return out


def match_key(term: str) -> str:
    k = term_key(term)
    return aliases().get(k, k)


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
