"""ML step: read dbt's fct_term_signals, score emergence, cluster topics, export marts.

Runs as Dagster assets (see trendscope/definitions.py). Every run is logged to MLflow.
"""
from __future__ import annotations

import logging
import os
from datetime import UTC, date, datetime, timedelta

import duckdb
import pandas as pd

from .. import review, storage
from ..config import CHART_SOURCES, DATA_DIR, WAREHOUSE, categories, detection
from ..features import extract_terms
from ..ingest import google_trends
from . import ai_check, clustering, formats, quality, scoring
from . import games_rising as rising

log = logging.getLogger(__name__)


def _read(sql: str, params: list | None = None) -> pd.DataFrame:
    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        return con.execute(sql, params).df()


def load_signals() -> pd.DataFrame:
    df = _read("select signal_date as date, source, category, term, value, docs, texts from fct_term_signals")
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def load_posts(since: date) -> pd.DataFrame:
    df = _read("""select post_id as id, source, channel, post_date as date, title, text, score, url
                  from stg_posts where post_date >= ?""", [since])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def load_shorts_posts(since: date) -> pd.DataFrame:
    """YouTube posts with the category whose search found them (formats.still_popular)."""
    df = _read("""select post_id, category, channel, post_date as date, title, text, score
                  from stg_posts where source = 'youtube' and post_date >= ?""", [since])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def still_popular(as_of: date, cfg: dict) -> pd.DataFrame:
    """Established meme formats as of a day (`detection.still_popular`); empty when it's off."""
    c = cfg.get("still_popular") or {}
    if not c.get("enabled"):
        return pd.DataFrame(columns=formats.COLS)
    days = c.get("window_days", formats.DEFAULTS["window_days"])
    return formats.still_popular(load_shorts_posts(as_of - timedelta(days=days)), as_of, c, cfg["recent_days"])


def default_as_of() -> date:
    # Wikipedia publishes a day late, so score through yesterday (UTC) for every source.
    return datetime.now(UTC).date() - timedelta(days=1)


def _level_args(cfg: dict) -> dict:
    """score_series kwargs for `detection.level_scoring` (robust log z for pageview-like sources)."""
    lv = cfg.get("level_scoring") or {}
    if not lv.get("enabled"):
        return {}
    return {"log_sources": frozenset(lv.get("sources", ["wikipedia"])),
            "min_log_spread": lv.get("min_log_spread", scoring.MIN_LOG_SPREAD)}


def compute_scores(sig: pd.DataFrame, as_of: date, cfg: dict,
                   posts: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Clean and score every series as of a day. Pure (no writes), so the backtest can replay history.

    posts (load_posts, any range; only days <= as_of are read): needed for `detection.generic_terms`
    and `tag_only_terms`; without them those two reject nothing. Returns (scores, source status); rejected series stay in
    scores with a `rejected_reason`.
    """
    sig, status = quality.clean_signals(sig, as_of, cfg["recent_days"])
    overrides = cfg.get("source_overrides", {})
    level = _level_args(cfg)
    listed = scoring.list_args(cfg)
    text = sig[sig["docs"].notna()]
    ts = sig[sig["docs"].isna()].drop(columns=["docs", "texts"], errors="ignore")
    parts = [scoring.score_series(text, as_of, cfg["recent_days"], cfg["baseline_days"], cfg["min_recent_docs"],
                                  **listed)]
    special = [s for s in overrides if "recent_days" in overrides[s]]
    for src in special:  # sources with their own "now" window
        parts.append(scoring.score_series(ts[ts["source"] == src], as_of, overrides[src]["recent_days"],
                                          cfg["baseline_days"], **level))
    parts.append(scoring.score_series(ts[~ts["source"].isin(special)], as_of, cfg["recent_days"], cfg["baseline_days"],
                                      **listed, **level))
    scores = pd.concat([p for p in parts if not p.empty] or [pd.DataFrame()], ignore_index=True)
    scores = _source_filters(scores, overrides)
    scores = quality.flag_generic_terms(scores, posts, as_of, cfg["recent_days"], cfg.get("generic_terms"))
    scores = quality.flag_tag_only_terms(scores, posts, as_of, cfg["recent_days"], cfg.get("tag_only_terms"))
    return quality.flag_copied_posts(scores, cfg.get("copied_posts")), status


def filter_posts(cfg: dict, since: date) -> pd.DataFrame | None:
    """Posts the generic-term and tag-only checks read (their sources only), or None when both are off."""
    g, sources = cfg.get("generic_terms") or {}, set()
    if g.get("enabled"):
        sources |= set(g.get("sources", quality.GENERIC_DEFAULTS["sources"]))
    if (cfg.get("tag_only_terms") or {}).get("enabled"):
        sources.add("youtube")
    if not sources:
        return None
    posts = load_posts(since)
    return posts[posts["source"].isin(sources)]


def _source_filters(scores: pd.DataFrame, overrides: dict) -> pd.DataFrame:
    """Drop series below a source's own level or steadiness bar (config source_overrides)."""
    for src, o in overrides.items():
        if scores.empty:
            break
        mine = scores["source"] == src
        if "min_level" in o:  # too little interest to trust the movement
            scores = scores[~(mine & (scores["recent_mean"] < o["min_level"]))]
            mine = scores["source"] == src
        if "min_abs_growth" in o and "abs_growth" in scores:  # a big ratio on a handful of extra views/day
            scores = scores[~(mine & (scores["abs_growth"] < o["min_abs_growth"]))]
            mine = scores["source"] == src
        if "min_nonzero_share" in o:  # flickers between 0 and a value: too rare to measure
            scores = scores[~(mine & (scores["recent_nonzero"] < o["min_nonzero_share"]))]
    return scores


def score_terms(as_of: date | None = None) -> pd.DataFrame:
    cfg = detection()
    as_of = as_of or default_as_of()
    scores, status = compute_scores(load_signals(), as_of, cfg, filter_posts(cfg, as_of - timedelta(days=cfg["recent_days"])))
    storage.write_mart("source_status", status)
    _write_rejected(scores, as_of)
    if scores.empty:
        storage.write_mart("trend_scores", scores)
        storage.write_mart("games_movers", scores)
        return scores
    storage.write_mart("trend_scores", scores)
    for mart, sources, n in [("games_movers", {"steam_players", "steam_charts", "twitch_viewers", "roblox_players"}, 40),
                             ("media_movers", CHART_SOURCES, 60)]:
        movers = scores[scores["source"].isin(sources) & (scores["velocity"] > 0)].head(n) if len(scores) else scores
        storage.write_mart(mart, movers)
    return scores


REJECTED_COLS = ["as_of", "term", "source", "category", "rejected_reason", "generic_zipf", "name_share",
                 "story_share", "story_terms", "text_share", "title_share", "emergence_score", "zscore", "velocity", "recent_docs"]


def _write_rejected(scores: pd.DataFrame, as_of: date) -> None:
    """Today's rejected candidates (rejected_terms) and every day's (rejected_history), for review."""
    rej = scores[scores["rejected_reason"].notna()] if "rejected_reason" in scores else scores.iloc[:0]
    rej = rej.assign(as_of=as_of).reindex(columns=REJECTED_COLS)
    storage.write_mart("rejected_terms", rej)
    path = storage.MARTS_DIR / "rejected_history.parquet"
    hist = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=REJECTED_COLS)
    hist = hist[pd.to_datetime(hist["as_of"]).dt.date != as_of]
    pd.concat([d for d in (hist, rej) if not d.empty] or [rej], ignore_index=True).to_parquet(path, index=False)


AI_ROUNDS = 3  # dropping terms lets others onto the board, so ask again about those, but not forever


def _ai_rejections(scores: pd.DataFrame, posts: pd.DataFrame, as_of: date, cfg: dict) -> pd.DataFrame:
    """Reject board terms the AI check says name nothing (ai_check.py). Without a key, scores come back unchanged."""
    settings, before = cfg.get("ai_check"), scores
    for _ in range(AI_ROUNDS):
        board = scoring.leaderboard(scores, top_k=cfg["top_k"], **cfg.get("leaderboard", {}))
        reasons = ai_check.rejections(ai_check.verdicts(board, posts, as_of, settings), settings)
        if not reasons:
            break
        by_key = {scoring.match_key(t): why for t, why in reasons.items()}  # every spelling and source of the term
        why = scores["term"].map(scoring.match_key).map(by_key)
        old = scores["rejected_reason"] if "rejected_reason" in scores else pd.Series(pd.NA, index=scores.index, dtype=object)
        scores = scores.assign(rejected_reason=old.where(old.notna(), why))
    if scores is not before:
        storage.write_mart("trend_scores", scores)
        _write_rejected(scores, as_of)
    return scores


def build_leaderboard(scores: pd.DataFrame) -> pd.DataFrame:
    cfg = detection()
    if scores.empty:
        return pd.DataFrame()
    as_of = scores["as_of"].iloc[0]
    posts = load_posts(as_of - timedelta(days=cfg["recent_days"] + 3))
    scores = _ai_rejections(scores, posts, as_of, cfg)
    board = scoring.leaderboard(scores, top_k=cfg["top_k"], **cfg.get("leaderboard", {}))
    hits = _posts_per_term(board, posts)
    board = merge_fragments(board, hits, cfg.get("same_story"))
    board["gt_confirmed"] = pd.NA
    if cfg.get("confirm_with_google_trends") and not board.empty:
        board = _confirm_with_google_trends(board, as_of, cfg)
    found = still_popular(as_of, cfg)
    board = formats.add_to_board(board, found, cfg.get("leaderboard", {}).get("min_score", 10.0),
                                 (cfg.get("still_popular") or {}).get("min_channels", formats.DEFAULTS["min_channels"]))
    for f in found.itertuples():  # every spelling's posts, not only the spaced phrase's
        hits[f.term] = posts.index[(posts["source"] == "youtube") & posts["id"].isin(f.posts)].tolist()
    board = scoring.label_trends(board, _chain_share(board, as_of, cfg["recent_days"]))
    board = clustering.cluster_terms(board, posts, hits)
    board["as_of"] = as_of

    storage.write_mart("leaderboard", board)
    storage.write_mart("sample_posts", _sample_posts(board, posts, hits))
    storage.write_mart("timeseries", _timeseries_for(board, as_of))
    _append_history(board)
    review.update(board)
    _log_mlflow(board, scores, cfg)
    return board


def wiki_breakouts(as_of: date | None = None, top_k: int = 30) -> pd.DataFrame:
    top = _read("select signal_date as date, source, category, term, value from fct_wiki_top_daily")
    scored = score_wiki_top(top, as_of or default_as_of(), detection(), top_k)
    storage.write_mart("wiki_breakouts", scored)
    return scored


def score_wiki_top(top: pd.DataFrame, as_of: date, cfg: dict, top_k: int | None = 30) -> pd.DataFrame:
    """Score Wikipedia's daily top-1000 lists (fct_wiki_top_daily rows). Pure, so baselines can replay it."""
    top = top.assign(date=pd.to_datetime(top["date"]).dt.date)
    top = top[top["date"] <= as_of]
    level = _level_args(cfg)
    if level:  # missing from the top 1000 = below that day's cutoff, not 0 (see scoring.fill_censored)
        first = top.groupby("term")["date"].min()
        top = scoring.fill_censored(top).drop(columns="censored")
        level = {**level, "log_sources": level["log_sources"] | {"wikipedia_top"}}
    scored = scoring.score_series(top, as_of, cfg["recent_days"], cfg["baseline_days"], **level)
    if level and not scored.empty:  # novelty from the first day in the list, not the filled cutoff days
        recent_start = as_of - timedelta(days=cfg["recent_days"] - 1)
        scored["first_seen"] = scored["term"].map(first)
        scored["is_new"] = scored["first_seen"] >= recent_start - timedelta(days=7)
        parts = scoring._emergence_parts(scored)
        scored[parts.columns] = parts
        scored = scored.sort_values("emergence_score", ascending=False)
    return scored if top_k is None else scored.head(top_k)


def youtube_top_shorts(top_k: int = 30) -> pd.DataFrame:
    """Shorts gaining views fastest, for the dashboard."""
    df = _read(f"""select video_id, title, category, channel, url, published_at, views, likes,
                          views_per_day, like_rate
                   from fct_youtube_view_growth
                   where title is not null and category <> 'trending'
                   order by views_per_day desc limit {top_k}""")
    storage.write_mart("youtube_top_shorts", df)
    return df


# Dashboard label -> (staging table, date column) for the "Data sources" panel. stg_posts is split by source.
COUNT_TABLES = {
    "wikipedia": ("stg_wiki_pageviews", "signal_date"), "wikipedia_top": ("stg_wiki_top", "signal_date"),
    "google_trends": ("stg_gtrends", "signal_date"), "gdelt": ("stg_gdelt_news", "signal_date"),
    "steam": ("stg_steam_players", "signal_date"),
    "steam_tracked": ("stg_steam_tracked", "signal_date"),
    "twitch": ("stg_twitch_games", "signal_date"), "roblox": ("stg_roblox_games", "signal_date"),
    "youtube_view_snapshots": ("stg_yt_video_stats", "snapshot_date"),
}


def source_counts() -> pd.DataFrame:
    """Rows collected per source, so the dashboard shows every source working, even while warming up."""
    df = _read(" union all ".join(
        ["select source, count(*) as rows, count(distinct post_date) as days, max(post_date) as latest "
         "from stg_posts group by all"]
        + [f"select '{label}', count(*), count(distinct {col}), max({col}) from {table}"
           for label, (table, col) in COUNT_TABLES.items()]
        # chart sources share one table, so count them per source
        + ["select source, count(*), count(distinct signal_date), max(signal_date) from stg_charts group by all"]))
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


def games_rising() -> pd.DataFrame:
    """Smaller Steam games and Roblox experiences with the fastest-growing player counts (see games_rising.py)."""
    from ..config import load_config
    cfg = load_config().get("games", {}).get("rising", {})
    snap = _read("""
        select 'steam' as platform, appid::varchar as id, signal_date as date, game as name, players,
               date_diff('day', try_strptime(released, ['%b %d, %Y', '%d %b, %Y', '%B %d, %Y'])::date,
                         signal_date) as age_days,
               'https://store.steampowered.com/app/' || appid as url
        from stg_steam_tracked
        union all
        select 'roblox', universe_id::varchar, signal_date, game, players,
               date_diff('day', created::date, signal_date),
               'https://www.roblox.com/games/start?universeId=' || universe_id
        from stg_roblox_games
    """)
    # the latest name per game, so a renamed Roblox experience shows its current title
    snap["name"] = snap.sort_values("date").groupby(["platform", "id"])["name"].transform("last")
    df = rising.rank_rising(snap, cfg)
    storage.write_mart("games_rising", df)
    return df


def memes_now(top_k: int = 30) -> pd.DataFrame:
    """Latest Roblox games by live players, with their change vs the oldest snapshot of the last 7 days.

    Shown on the dashboard from the first run, while Roblox warms up for scoring.
    """
    df = _read(f"""
        with rbx as (
            select *, max(signal_date) over () as latest from stg_roblox_games
        ),
        rbx_prev as (
            select universe_id, players as prev_players from rbx
            where signal_date = (select min(signal_date) from rbx where signal_date >= latest - 7)
              and signal_date < latest
        )
        select 'roblox' as source, r.game as item,
               row_number() over (order by r.players desc) as rank, r.players::double as value,
               r.players / nullif(p.prev_players, 0) - 1 as change,
               'https://www.roblox.com/games/start?universeId=' || r.universe_id as url
        from rbx r left join rbx_prev p using (universe_id)
        where r.signal_date = r.latest
        order by r.players desc limit {top_k}
    """)
    storage.write_mart("memes_now", df)
    return df


def charts_now(per_chart: int = 20) -> pd.DataFrame:
    """Latest day's top items of every chart, so media trends show before scoring warms up."""
    df = _read(f"""select source, chart, category, rank, title, creator, value, url, image_url
                   from stg_charts
                   qualify signal_date = max(signal_date) over (partition by source)
                       and rank <= {per_chart}
                   order by source, chart, rank""")
    storage.write_mart("charts_now", df)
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
    gt_days = cfg.get("source_overrides", {}).get("google_trends", {}).get("recent_days", 7)  # GT is noisier
    gt = scoring.score_series(extra, as_of, gt_days, cfg["baseline_days"])
    if gt.empty:
        return board
    # Same bar as scoring: a low or flickering Google Trends series can't confirm anything.
    kept = _source_filters(gt, cfg.get("source_overrides", {}))
    min_z = cfg.get("leaderboard", {}).get("min_zscore", 1.5)
    confirmed = (kept.set_index("term")["zscore"] > min_z).reindex(gt["term"], fill_value=False)
    board["gt_confirmed"] = board["term"].map(confirmed).astype("boolean")
    return board


def _chain_share(board, as_of, recent_days) -> pd.Series:
    """term -> share of its recent mentions (distinct accounts) that were chain posts."""
    if board.empty:
        return pd.Series(dtype=float)
    df = _read("""select term, sum(chain_docs) / nullif(sum(docs), 0) as share from int_term_daily
                  where list_contains(?, term) and signal_date between ? and ? group by term""",
               [list(board["term"]), as_of - timedelta(days=recent_days - 1), as_of])
    return df.set_index("term")["share"].astype(float)


def _timeseries_for(board, as_of, days=90):
    if board.empty:
        return pd.DataFrame(columns=["date", "source", "term", "value", "docs"])
    df = _read("""select signal_date as date, source, term, sum(value) as value, sum(docs) as docs
                  from fct_term_signals
                  where list_contains(?, term) and signal_date >= ?
                  group by all order by date""", [list(board["term"]), as_of - timedelta(days=days)])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


FRAGMENT_OVERLAP = 0.8  # share of a term's posts that also mention a higher-ranked term
FRAGMENT_MIN_POSTS = 5


def merge_fragments(board: pd.DataFrame, hits: dict[str, list], same_story: dict | None = None) -> pd.DataFrame:
    """One row per phrase: drop a term when most of its posts also mention a higher-ranked term.

    "how pinterest sees me: character, aesthetic, plushie, colour" used to fill five rows
    ("pinterest sees", "sees character", "character aesthetic", ...). The kept term lists the
    dropped ones in `variants`. With same_story (`detection.same_story`), a term also joins a story when it
    shares min_shared of the smaller term's posts and min_own of its own posts with any term already in it:
    "golmaal review" and "reaction golmaal" are one trailer though neither contains the other. min_own keeps a
    broad term ("anthropic") that a narrow one ("opus") only partly explains. Terms without posts (Wikipedia, Google Trends) are never merged.
    """
    if board.empty:
        return board.assign(variants=pd.Series(dtype=object))
    s = same_story if same_story and same_story.get("enabled") else None
    kept, variants, members = [], {}, {}

    def joins(mine: set, term: str) -> bool:
        other = set(hits.get(term, []))
        shared = len(mine & other)
        return (len(other) >= FRAGMENT_MIN_POSTS and shared >= s.get("min_shared", 0.6) * min(len(mine), len(other))
                and shared >= s.get("min_own", 0.4) * len(mine))

    for term in board.sort_values("trend_score", ascending=False)["term"]:
        mine = set(hits.get(term, []))
        home = None
        if len(mine) >= FRAGMENT_MIN_POSTS:
            home = next((k for k in kept if len(mine & set(hits.get(k, []))) >= FRAGMENT_OVERLAP * len(mine)), None)
            if home is None and s:
                home = next((k for k in kept if any(joins(mine, t) for t in members[k])), None)
        if home is None:
            kept.append(term)
            variants[term], members[term] = [], [term]
        else:
            variants[home].append(term)
            members[home].append(term)
    out = board[board["term"].isin(kept)].copy()
    out["variants"] = out["term"].map(variants)
    return out.reset_index(drop=True)


def _posts_per_term(board, posts) -> dict[str, list]:
    """Index labels of the posts mentioning each leaderboard term (tokenizes each post once)."""
    wanted, out = set(board["term"]), {t: [] for t in board["term"]}
    for i, text in posts["text"].items():
        for t in extract_terms(text, phrases=True) & wanted:
            out[t].append(i)
    return out


def _sample_posts(board, posts, hits, per_source=2, per_term=6):
    """Top posts per term, a couple from each source (YouTube views would otherwise outrank every like count)."""
    cols = ["term", "title", "url", "score", "source", "channel", "date"]
    if board.empty or posts.empty:
        return pd.DataFrame(columns=cols)
    rows = []
    for term in board["term"]:
        top = (posts.loc[hits[term]].sort_values("score", ascending=False).groupby("source").head(per_source)
               .sort_values("score", ascending=False).head(per_term))
        rows.append(top.assign(term=term)[cols])
    return pd.concat(rows, ignore_index=True)


def _append_history(board):
    """Keep each day's leaderboard so the dashboard can show rank changes."""
    if board.empty:  # a quiet day: nothing to add (and an empty board lacks these columns)
        return
    path = storage.MARTS_DIR / "leaderboard_history.parquet"
    cols = ["as_of", "term", "category", "trend_score", "topic"]
    hist = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=cols)
    hist = hist[hist["as_of"] != board["as_of"].iloc[0]]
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
        mlflow.log_params({"weights": ",".join(f"{k}={v}" for k, v in scoring.WEIGHTS.items())})
        mlflow.log_metrics({
            "series_scored": len(scores),
            "leaderboard_size": len(board),
            "top_score": float(board["trend_score"].max()) if len(board) else 0.0,
            "n_topics": int(board["cluster_id"].nunique()) if len(board) else 0,
            "multi_source_terms": int((board["n_sources_agree"] >= 2).sum()) if len(board) else 0,
        })
        if not board.empty:
            mlflow.log_table(board.astype({c: str for c in ("sources", "variants", "confirmed_by", "confidence_notes") if c in board}).drop(columns=["as_of"]), "leaderboard.json")
