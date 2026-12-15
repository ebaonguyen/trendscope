"""ML step: read dbt's fct_term_signals, score emergence, cluster topics, export marts.

Runs as Dagster assets (see trendscope/definitions.py). Every run is logged to MLflow.
"""
from __future__ import annotations

import logging
import os
from datetime import UTC, date, datetime, timedelta

import duckdb
import pandas as pd

from .. import storage
from ..config import DATA_DIR, WAREHOUSE, categories, detection
from ..features import extract_terms
from ..ingest import google_trends
from . import clustering, quality, scoring

log = logging.getLogger(__name__)


def _read(sql: str) -> pd.DataFrame:
    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        return con.execute(sql).df()


def load_signals() -> pd.DataFrame:
    df = _read("select signal_date as date, source, category, term, value, docs from fct_term_signals")
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def load_posts(since: date) -> pd.DataFrame:
    df = _read(f"""select post_id as id, source, channel, post_date as date, title, text, score, url
                   from stg_posts where post_date >= date '{since.isoformat()}'""")
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def default_as_of() -> date:
    # Wikipedia publishes a day late, so score through yesterday (UTC) for every source.
    return datetime.now(UTC).date() - timedelta(days=1)


def score_terms(as_of: date | None = None) -> pd.DataFrame:
    cfg = detection()
    as_of = as_of or default_as_of()
    sig, status = quality.clean_signals(load_signals(), as_of, cfg["recent_days"])
    storage.write_mart("source_status", status)
    overrides = cfg.get("source_overrides", {})
    text = sig[sig["docs"].notna()]
    ts = sig[sig["docs"].isna()].drop(columns="docs")
    parts = [scoring.score_series(text, as_of, cfg["recent_days"], cfg["baseline_days"], cfg["min_recent_docs"])]
    special = [s for s in overrides if "recent_days" in overrides[s]]
    for src in special:  # sources with their own "now" window
        parts.append(scoring.score_series(ts[ts["source"] == src], as_of, overrides[src]["recent_days"],
                                          cfg["baseline_days"]))
    parts.append(scoring.score_series(ts[~ts["source"].isin(special)], as_of, cfg["recent_days"], cfg["baseline_days"]))
    scores = pd.concat([p for p in parts if not p.empty], ignore_index=True) if any(len(p) for p in parts) \
        else pd.DataFrame()
    for src, o in overrides.items():  # too little interest to trust the movement
        if "min_level" in o and len(scores):
            scores = scores[~((scores["source"] == src) & (scores["recent_mean"] < o["min_level"]))]
    storage.write_mart("trend_scores", scores)
    game_sources = {"steam_players", "steam_charts", "twitch_viewers", "roblox_players"}
    games = scores[scores["source"].isin(game_sources) & (scores["velocity"] > 0)] if len(scores) else scores
    storage.write_mart("games_movers", games.head(40) if len(games) else pd.DataFrame())
    return scores


def build_leaderboard(scores: pd.DataFrame, confirm: bool = True) -> pd.DataFrame:
    cfg = detection()
    if scores.empty:
        return pd.DataFrame()
    as_of = scores["as_of"].iloc[0]
    board = scoring.leaderboard(scores, top_k=cfg["top_k"], **cfg.get("leaderboard", {}))
    board["gt_confirmed"] = pd.NA
    if confirm and cfg.get("confirm_with_google_trends") and not board.empty:
        board = _confirm_with_google_trends(board, as_of, cfg)
    posts = load_posts(as_of - timedelta(days=cfg["recent_days"] + 3))
    board = clustering.cluster_terms(board, posts)
    board["as_of"] = as_of

    storage.write_mart("leaderboard", board)
    storage.write_mart("sample_posts", _sample_posts(board, posts))
    storage.write_mart("timeseries", _timeseries_for(board, as_of))
    _append_history(board)
    _log_mlflow(board, scores, cfg)
    return board


def wiki_breakouts(as_of: date | None = None, top_k: int = 30) -> pd.DataFrame:
    cfg = detection()
    as_of = as_of or default_as_of()
    top = _read("select signal_date as date, source, category, term, value from fct_wiki_top_daily")
    scored = scoring.score_series(top, as_of, cfg["recent_days"], cfg["baseline_days"]).head(top_k)
    storage.write_mart("wiki_breakouts", scored)
    return scored


def youtube_top_shorts(top_k: int = 30) -> pd.DataFrame:
    """Shorts gaining views fastest, for the dashboard."""
    df = _read(f"""select video_id, title, category, channel, url, published_at, views, likes,
                          views_per_day, like_rate
                   from fct_youtube_view_growth
                   where title is not null and category <> 'trending'
                   order by views_per_day desc limit {top_k}""")
    storage.write_mart("youtube_top_shorts", df)
    return df


def source_counts() -> pd.DataFrame:
    """Rows collected per source, so the dashboard shows every source working, even while warming up."""
    df = _read("""
        select source, count(*) as rows, count(distinct post_date) as days, max(post_date) as latest
        from stg_posts group by all
        union all select 'wikipedia', count(*), count(distinct signal_date), max(signal_date) from stg_wiki_pageviews
        union all select 'wikipedia_top', count(*), count(distinct signal_date), max(signal_date) from stg_wiki_top
        union all select 'google_trends', count(*), count(distinct signal_date), max(signal_date) from stg_gtrends
        union all select 'steam', count(*), count(distinct signal_date), max(signal_date) from stg_steam_players
        union all select 'twitch', count(*), count(distinct signal_date), max(signal_date) from stg_twitch_games
        union all select 'roblox', count(*), count(distinct signal_date), max(signal_date) from stg_roblox_games
        union all select 'imgflip', count(*), count(distinct signal_date), max(signal_date) from stg_imgflip_templates
        union all select 'mastodon', count(*), count(distinct signal_date), max(signal_date) from stg_mastodon_tags
        union all select 'youtube_view_snapshots', count(*), count(distinct snapshot_date), max(snapshot_date)
        from stg_yt_video_stats
    """)
    storage.write_mart("source_counts", df)
    return df


def games_now(top_k: int = 25) -> pd.DataFrame:
    """Latest day's top games: Steam peak players, Twitch viewers, Steam chart positions."""
    df = _read(f"""
        with steam as (
            select lower(game) as key, game, players, peak_players, rank as steam_rank
            from stg_steam_players
            where signal_date = (select max(signal_date) from stg_steam_players)
        ),
        twitch as (
            select lower(game) as key, game, viewers, rank as twitch_rank
            from stg_twitch_games
            where signal_date = (select max(signal_date) from stg_twitch_games)
        ),
        charts as (
            select lower(game) as key, string_agg(chart || ' #' || rank, ', ') as store_charts
            from stg_steam_featured
            where signal_date = (select max(signal_date) from stg_steam_featured)
            group by 1
        )
        select coalesce(s.game, t.game) as game,
               greatest(s.players, s.peak_players) as steam_peak_players,
               t.viewers as twitch_viewers,
               c.store_charts
        from steam s
        full outer join twitch t using (key)
        left join charts c on c.key = coalesce(s.key, t.key)
        order by coalesce(s.steam_rank, 999), coalesce(t.twitch_rank, 999)
        limit {top_k}
    """)
    storage.write_mart("games_now", df)
    return df


def memes_now(top_k: int = 30) -> pd.DataFrame:
    """Latest Imgflip templates, Mastodon hashtags and Roblox games, with their change over the last week.

    Shown on the dashboard from the first run, while these sources warm up for scoring.
      imgflip    rank today, places climbed since the oldest snapshot of the last 7 days (null = new)
      mastodon   accounts on the latest complete day vs the average of the 6 days before
      roblox     live players today vs the oldest snapshot of the last 7 days
    """
    df = _read(f"""
        with img as (
            select *, max(signal_date) over () as latest from stg_imgflip_templates
        ),
        img_prev as (
            select template_id, rank as prev_rank from img
            where signal_date = (select min(signal_date) from img where signal_date >= latest - 7)
              and signal_date < latest
        ),
        imgflip as (
            select 'imgflip' as source, i.template as item, i.rank, i.captions::double as value,
                   (p.prev_rank - i.rank)::double as change, i.url
            from img i left join img_prev p using (template_id)
            where i.signal_date = i.latest
            order by i.rank limit {top_k}
        ),
        tags as (
            -- today's row is still filling up, so use the latest complete day
            select * from stg_mastodon_tags
            where signal_date < (select max(signal_date) from stg_mastodon_tags)
        ),
        mastodon as (
            select 'mastodon' as source, '#' || t.tag as item,
                   row_number() over (order by t.accounts desc) as rank,
                   t.accounts::double as value,
                   t.accounts / nullif(avg(b.accounts), 0) - 1 as change,
                   'https://mastodon.social/tags/' || t.tag as url
            from tags t
            left join tags b on b.tag = t.tag and b.signal_date between t.signal_date - 6 and t.signal_date - 1
            where t.signal_date = (select max(signal_date) from tags)
            group by t.tag, t.accounts
            order by t.accounts desc limit {top_k}
        ),
        rbx as (
            select *, max(signal_date) over () as latest from stg_roblox_games
        ),
        rbx_prev as (
            select universe_id, players as prev_players from rbx
            where signal_date = (select min(signal_date) from rbx where signal_date >= latest - 7)
              and signal_date < latest
        ),
        roblox as (
            select 'roblox' as source, r.game as item,
                   row_number() over (order by r.players desc) as rank, r.players::double as value,
                   r.players / nullif(p.prev_players, 0) - 1 as change,
                   'https://www.roblox.com/games/start?universeId=' || r.universe_id as url
            from rbx r left join rbx_prev p using (universe_id)
            where r.signal_date = r.latest
            order by r.players desc limit {top_k}
        )
        select * from imgflip union all by name
        select * from mastodon union all by name
        select * from roblox
    """)
    storage.write_mart("memes_now", df)
    return df


# ---------- helpers ----------

def _confirm_with_google_trends(board, as_of, cfg):
    watched = {t.lower() for c in categories().values() for t in c.get("google_trends", [])}
    todo = [(r.category, r.term) for r in board.itertuples()
            if "google_trends" not in r.sources and r.term not in watched][: cfg["confirm_with_google_trends"]]
    extra = google_trends.fetch_terms(todo) if todo else pd.DataFrame()
    if extra.empty:
        return board
    extra["fetched_at"] = datetime.now(UTC)
    storage.write_raw("gtrends_confirm", extra)  # audit trail only; never fed back in as a signal
    extra["date"] = pd.to_datetime(extra["date"]).dt.date
    gt = scoring.score_series(extra, as_of, 7, cfg["baseline_days"])  # GT is noisier day to day
    if not gt.empty:
        board["gt_confirmed"] = board["term"].map(gt.set_index("term")["zscore"] > 1.5).astype("boolean")
    return board


def _timeseries_for(board, as_of, days=90):
    if board.empty:
        return pd.DataFrame(columns=["date", "source", "term", "value", "docs"])
    terms = ", ".join("'" + t.replace("'", "''") + "'" for t in board["term"])
    df = _read(f"""select signal_date as date, source, term, sum(value) as value, sum(docs) as docs
                   from fct_term_signals
                   where term in ({terms}) and signal_date >= date '{(as_of - timedelta(days=days)).isoformat()}'
                   group by all order by date""")
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def _sample_posts(board, posts, per_source=2, per_term=6):
    """Top posts per term, a couple from each source (YouTube views would otherwise outrank every like count)."""
    cols = ["term", "title", "url", "score", "source", "channel", "date"]
    if board.empty or posts.empty:
        return pd.DataFrame(columns=cols)
    post_terms = posts["text"].map(lambda t: extract_terms(t, phrases=True))
    rows = []
    for term in board["term"]:
        hits = posts[post_terms.map(lambda ts, t=term: t in ts)]
        top = (hits.sort_values("score", ascending=False).groupby("source").head(per_source)
               .sort_values("score", ascending=False).head(per_term))
        rows.append(top.assign(term=term)[cols])
    return pd.concat(rows, ignore_index=True)


def _append_history(board):
    """Keep each day's leaderboard so the dashboard can show rank changes."""
    path = storage.MARTS_DIR / "leaderboard_history.parquet"
    cols = ["as_of", "term", "category", "trend_score", "topic"]
    hist = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=cols)
    hist = hist[hist["as_of"] != board["as_of"].iloc[0]] if not board.empty else hist
    pd.concat([hist, board[cols]], ignore_index=True).to_parquet(path, index=False)


def _log_mlflow(board, scores, cfg):
    """Track each scoring run: parameters, summary metrics, and the leaderboard itself."""
    try:
        import mlflow
    except ImportError:
        log.info("mlflow not installed, skipping run tracking")
        return
    # Default: a SQLite tracking DB committed with the data, so run history survives CI runs.
    # Browse it with: mlflow ui --backend-store-uri sqlite:///data/mlflow.db
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{(DATA_DIR / 'mlflow.db').resolve()}"))
    try:
        _log_run(mlflow, board, scores, cfg)
    except Exception as e:  # noqa: BLE001  tracking must never break the pipeline
        log.warning("mlflow logging failed: %s", e)


def _log_run(mlflow, board, scores, cfg):
    name = "trendscope-emergence"
    if mlflow.get_experiment_by_name(name) is None:  # keep artifacts next to the tracking DB
        mlflow.create_experiment(name, artifact_location=(DATA_DIR / "mlartifacts").resolve().as_uri())
    mlflow.set_experiment(name)
    with mlflow.start_run(run_name=f"daily-{board['as_of'].iloc[0] if not board.empty else 'empty'}"):
        mlflow.log_params({k: cfg[k] for k in ("recent_days", "baseline_days", "min_recent_docs", "top_k")})
        mlflow.log_params({"weights": "z=.45,velocity=.35,accel=.10,anomaly=.10", "iforest_contamination": 0.05})
        mlflow.log_metrics({
            "series_scored": len(scores),
            "leaderboard_size": len(board),
            "anomaly_rate": float(scores["anomaly"].mean()) if len(scores) else 0.0,
            "top_score": float(board["trend_score"].max()) if len(board) else 0.0,
            "n_topics": int(board["cluster_id"].nunique()) if len(board) else 0,
            "multi_source_terms": int((board["n_sources_agree"] >= 2).sum()) if len(board) else 0,
        })
        if not board.empty:
            mlflow.log_table(board.astype({"sources": str}).drop(columns=["as_of"]), "leaderboard.json")
