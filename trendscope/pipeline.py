"""Plain-Python pipeline steps. flows.py wraps these in Prefect tasks."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from . import storage
from .config import categories, detection
from .detect import clustering, scoring, terms
from .ingest import google_trends, hackernews, reddit, wikipedia

log = logging.getLogger(__name__)
POST_DATASETS = ("reddit_posts", "hn_posts")


# ---------- ingest ----------

def ingest_reddit() -> int:
    df = reddit.ingest()
    storage.write_raw("reddit_posts", df)
    return len(df)


def ingest_hackernews() -> int:
    df = hackernews.ingest(days=2 if storage.has_raw("hn_posts") else 45)  # backfill on first run
    storage.write_raw("hn_posts", df)
    return len(df)


def ingest_wikipedia() -> int:
    first = not storage.has_raw("wiki_pageviews")
    watch = wikipedia.ingest_watchlist(days=90 if first else 10)
    top = wikipedia.ingest_top(days=35 if not storage.has_raw("wiki_top") else 2)
    storage.write_raw("wiki_pageviews", watch)
    storage.write_raw("wiki_top", top)
    return len(watch) + len(top)


def ingest_google_trends() -> int:
    df = google_trends.ingest_watchlist()
    if not df.empty:
        df["fetched_at"] = datetime.now(timezone.utc)
    storage.write_raw("gtrends", df)
    return len(df)


# ---------- transform ----------

def load_posts() -> pd.DataFrame:
    frames = [storage.query(f"SELECT * FROM {{{d}}}") for d in POST_DATASETS if storage.has_raw(d)]
    frames = [f for f in frames if not f.empty]
    return terms.load_posts(pd.concat(frames, ignore_index=True)) if frames else pd.DataFrame()


def load_timeseries() -> pd.DataFrame:
    """Wikipedia + Google Trends daily values, newest snapshot wins for each (term, date)."""
    frames = []
    if storage.has_raw("wiki_pageviews"):
        frames.append(storage.query(
            "SELECT DISTINCT date, source, category, term, value FROM {wiki_pageviews}"))
    if storage.has_raw("gtrends"):
        # Google Trends rescales 0-100 on every request, so only use the latest pull per term.
        frames.append(storage.query("""
            SELECT date, source, category, term, value FROM {gtrends}
            QUALIFY fetched_at = max(fetched_at) OVER (PARTITION BY term)"""))
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame()
    ts = pd.concat(frames, ignore_index=True)
    ts["date"] = pd.to_datetime(ts["date"]).dt.date
    return ts.groupby(["date", "source", "category", "term"], as_index=False)["value"].max()


# ---------- detect ----------

def detect(as_of: date | None = None, confirm: bool = True) -> dict[str, int]:
    cfg = detection()
    as_of = as_of or (datetime.now(timezone.utc).date() - timedelta(days=1))
    posts = load_posts()
    daily = terms.term_daily(posts)
    ts = load_timeseries()

    text_scores = scoring.score_series(daily, as_of, cfg["recent_days"], cfg["baseline_days"],
                                       cfg["min_recent_docs"])
    ts_scores = scoring.score_series(ts, as_of, cfg["recent_days"], cfg["baseline_days"])
    scores = pd.concat([text_scores, ts_scores], ignore_index=True)

    board = scoring.leaderboard(scores, top_k=cfg["top_k"])
    if confirm and not board.empty and cfg.get("confirm_with_google_trends"):
        board, extra = _confirm_with_google_trends(board, as_of, cfg)
        ts = pd.concat([ts, extra], ignore_index=True) if not extra.empty else ts
    recent_posts = posts[posts["date"] >= as_of - timedelta(days=cfg["recent_days"] + 3)] if not posts.empty else posts
    board = clustering.cluster_terms(board, recent_posts)
    board["as_of"] = as_of

    storage.write_mart("trend_scores", scores)
    storage.write_mart("leaderboard", board)
    storage.write_mart("timeseries", _timeseries_for(board, daily, ts, as_of))
    storage.write_mart("sample_posts", _sample_posts(board, recent_posts))
    storage.write_mart("wiki_breakouts", _wiki_breakouts(as_of, cfg))
    _append_history(board)
    return {"posts": len(posts), "series_scored": len(scores), "leaderboard": len(board)}


def _confirm_with_google_trends(board, as_of, cfg):
    watched = {t.lower() for c in categories().values() for t in c.get("google_trends", [])}
    todo = [(r.category, r.term) for r in board.itertuples()
            if "google_trends" not in r.sources and r.term not in watched][: cfg["confirm_with_google_trends"]]
    extra = google_trends.fetch_terms(todo) if todo else pd.DataFrame()
    board["gt_confirmed"] = pd.NA
    if extra.empty:
        return board, extra
    extra["date"] = pd.to_datetime(extra["date"]).dt.date
    gt = scoring.score_series(extra, as_of, 7, cfg["baseline_days"])  # GT is noisier day to day
    confirmed = gt.set_index("term")["zscore"] > 1.5 if not gt.empty else pd.Series(dtype=bool)
    board["gt_confirmed"] = board["term"].map(confirmed).astype("boolean")
    return board, extra


def _timeseries_for(board, daily, ts, as_of, days=90):
    if board.empty:
        return pd.DataFrame(columns=["date", "source", "term", "value"])
    start = as_of - timedelta(days=days)
    keep = set(board["term"])
    parts = []
    if not daily.empty:
        parts.append(daily[daily["term"].isin(keep)][["date", "source", "term", "value", "docs"]])
    if not ts.empty:
        parts.append(ts[ts["term"].isin(keep)][["date", "source", "term", "value"]])
    out = pd.concat(parts, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"]).dt.date
    return out[out["date"] >= start].groupby(["date", "source", "term"], as_index=False).sum()


def _sample_posts(board, posts, per_term=5):
    if board.empty or posts.empty:
        return pd.DataFrame(columns=["term", "title", "url", "score", "source", "channel", "date"])
    post_terms = posts["text"].map(terms.extract_terms)
    rows = []
    for term in board["term"]:
        hits = posts[post_terms.map(lambda ts, t=term: t in ts)].nlargest(per_term, "score")
        rows.append(hits.assign(term=term)[["term", "title", "url", "score", "source", "channel", "date"]])
    return pd.concat(rows, ignore_index=True)


def _wiki_breakouts(as_of, cfg, top_k=30):
    if not storage.has_raw("wiki_top"):
        return pd.DataFrame()
    top = storage.query("SELECT DISTINCT date, article, views FROM {wiki_top}")
    top = top.assign(source="wikipedia_top", category="general",
                     term=top["article"].str.replace("_", " "), value=top["views"])
    scored = scoring.score_series(top, as_of, cfg["recent_days"], cfg["baseline_days"])
    return scored.head(top_k)


def _append_history(board):
    """Keep a small history of each day's leaderboard so the dashboard can show rank changes."""
    path = storage.MARTS_DIR / "leaderboard_history.parquet"
    cols = ["as_of", "term", "category", "trend_score", "topic"]
    hist = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=cols)
    hist = hist[hist["as_of"] != board["as_of"].iloc[0]] if not board.empty else hist
    pd.concat([hist, board[cols]], ignore_index=True).to_parquet(path, index=False)
