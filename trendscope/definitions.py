"""Dagster definitions: the whole pipeline as software-defined assets.

    raw/*  (Python ingest assets, one per source)
      -> dbt models: stg_* -> int_* -> fct_term_signals, fct_wiki_top_daily   (dagster-dbt)
        -> trend_scores -> leaderboard, wiki_breakouts                          (ML assets)

Local UI:   dagster dev -m trendscope.definitions
CLI run:    dagster job execute -m trendscope.definitions -j daily_refresh
"""

import dagster as dg
import pandas as pd
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

from . import storage
from .config import DBT_DIR
from .ingest import (
    bluesky,
    charts,
    gdelt,
    google_trends,
    hackernews,
    imgflip,
    mastodon,
    reddit,
    roblox,
    steam,
    twitch,
    wikipedia,
    youtube,
)
from .ml import memes, scope, score, shorts_terms, visuals

dbt_project = DbtProject(project_dir=DBT_DIR, profiles_dir=DBT_DIR)
dbt_project.prepare_if_dev()  # `dagster dev` re-parses the dbt project on reload


# ---------- ingest (raw landing zone) ----------
# Each source is best-effort: an API outage logs a warning and records 0 rows
# instead of failing the run, so the other sources still flow through to the dashboard.

def _land_many(context: dg.AssetExecutionContext, source: str, fetch, datasets: tuple[str, ...]):
    """For sources that land several datasets: fetch() returns {dataset: df}. Yields one result each."""
    storage.ensure_schemas()
    try:
        frames = fetch()
        for name, df in frames.items():
            storage.write_raw(name, df)
    except Exception as e:  # noqa: BLE001
        context.log.warning(f"{source}: source failed, skipping this run: {e}")
        frames = {}
    for name in datasets:
        yield dg.MaterializeResult(asset_key=["raw", name], metadata={"rows": len(frames.get(name, ()))})


def _land(context: dg.AssetExecutionContext, dataset: str, fetch) -> dg.MaterializeResult:
    storage.ensure_schemas()
    try:
        df = fetch()
        path = storage.write_raw(dataset, df)
    except Exception as e:  # noqa: BLE001
        context.log.warning(f"{dataset}: source failed, skipping this run: {e}")
        df, path = pd.DataFrame(), None
    return dg.MaterializeResult(metadata={"rows": len(df), "file": str(path) if path else "none"})


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Reddit posts (needs REDDIT_CLIENT_ID/SECRET from cloud runners).")
def reddit_posts(context):
    return _land(context, "reddit_posts", reddit.ingest)


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Hacker News stories via Algolia. Backfills 45 days on first run, and any missed days after.")
def hn_posts(context):
    return _land(context, "hn_posts", lambda: hackernews.ingest(days=storage.fetch_days("hn_posts", 45, 2)))


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Bluesky posts for each category's search queries (needs BSKY_HANDLE/APP_PASSWORD).")
def bsky_posts(context):
    # Search can reach back in time, so the first run with credentials backfills 4 weeks,
    # and later runs search each day missed since the last saved run.
    days = storage.fetch_days("bsky_posts", 28, 2)  # 2 = the last run was yesterday
    return _land(context, "bsky_posts", lambda: bluesky.ingest(backfill_days=days if days > 2 else 0))


@dg.multi_asset(
    outs={
        "youtube_posts": dg.AssetOut(key_prefix="raw", description="YouTube Shorts titles/tags per category search, plus US trending."),
        "yt_video_stats": dg.AssetOut(key_prefix="raw", description="Views/likes snapshot per video per run, for view growth."),
        "yt_video_meta": dg.AssetOut(key_prefix="raw", description="Title, tags, hashtags and cleaned description per Short."),
    },
    group_name="ingest", compute_kind="python", can_subset=False,
)
def youtube_shorts(context):
    """YouTube Data API v3 (needs YOUTUBE_API_KEY). Uses ~1,900 of the 10,000 free daily quota units."""
    names = ("youtube_posts", "yt_video_stats", "yt_video_meta")
    yield from _land_many(context, "youtube", lambda: dict(zip(names, youtube.ingest(), strict=True)), names)


@dg.multi_asset(
    outs={
        "steam_players": dg.AssetOut(key_prefix="raw", description="Concurrent players, Steam's most-played games."),
        "steam_featured": dg.AssetOut(key_prefix="raw", description="Steam store top sellers / new releases."),
        "steam_apps": dg.AssetOut(key_prefix="raw", description="App id -> name cache."),
        "steam_tracked": dg.AssetOut(key_prefix="raw", description="Current players for new, top-selling and "
                                                                   "recently seen games, to measure growth."),
    },
    group_name="ingest", compute_kind="python", can_subset=False,
)
def steam_charts(context):
    """Steam Web API + store endpoints. No key needed."""
    yield from _land_many(context, "steam", steam.ingest, ("steam_players", "steam_featured", "steam_apps",
                                                         "steam_tracked"))


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Twitch top games and live viewers (needs TWITCH_CLIENT_ID/SECRET).")
def twitch_games(context):
    return _land(context, "twitch_games", twitch.ingest)


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Roblox experiences by live players (explore API charts, no key).")
def roblox_games(context):
    return _land(context, "roblox_games", roblox.ingest)


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Imgflip's top meme templates by recent captions (no key).")
def imgflip_templates(context):
    return _land(context, "imgflip_templates", imgflip.ingest)


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Mastodon trending hashtags with 7 days of history (no key).")
def mastodon_tags(context):
    return _land(context, "mastodon_tags", mastodon.ingest)


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Daily charts: Apple Music/Podcasts/App Store, AniList, Open Library, Google Trending now; "
                      "TMDB, Trakt and Last.fm when their keys are set.")
def media_charts(context):
    return _land(context, "charts", charts.ingest)


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Daily Wikipedia pageviews for watchlist articles, last 90 days every run.")
def wiki_pageviews(context):
    # One request per article whatever the range, so always ask for 90 days: articles added
    # to the watchlist later get their full history too (they used to get only 10 days).
    return _land(context, "wiki_pageviews", wikipedia.ingest_watchlist)


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Top 1000 English Wikipedia articles per day. Backfills 35 days on first run, and any missed days after.")
def wiki_top(context):
    return _land(context, "wiki_top", lambda: wikipedia.ingest_top(days=storage.fetch_days("wiki_top", 35, 2)))


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="Google Trends interest for watchlist terms (unofficial API, often rate-limited).")
def gtrends(context):
    def fetch():
        df = google_trends.ingest_watchlist()
        if not df.empty:
            df["fetched_at"] = pd.Timestamp.now(tz="UTC")
        return df
    return _land(context, "gtrends", fetch)


@dg.asset(key_prefix="raw", group_name="ingest", compute_kind="python",
          description="GDELT news articles per day for watchlist terms (no key), last 90 days every run.")
def gdelt_news(context):
    return _land(context, "gdelt_news", gdelt.ingest_watchlist)


# ---------- transform (dbt) ----------

@dbt_assets(manifest=dbt_project.manifest_path, project=dbt_project)
def dbt_models(context: dg.AssetExecutionContext, dbt: DbtCliResource):
    storage.ensure_schemas()  # a source added since the last ingest still needs its (empty) schema file
    yield from dbt.cli(["build"], context=context).stream()


# ---------- ML ----------

@dg.asset(deps=["fct_term_signals"], group_name="ml", compute_kind="scikit-learn",
          description="Velocity, z-score, acceleration, novelty and cooling per series.")
def trend_scores(context) -> pd.DataFrame:
    scores = score.score_terms()
    context.add_output_metadata({"series": len(scores)})
    return scores


@dg.asset(deps=["stg_posts"], group_name="ml", compute_kind="scikit-learn",
          description="Ranked emerging terms with topic clusters; exported for the dashboards and logged to MLflow.")
def leaderboard(context, trend_scores: pd.DataFrame) -> pd.DataFrame:
    board = score.build_leaderboard(trend_scores)
    if not board.empty:
        context.add_output_metadata({
            "terms": len(board),
            "preview": dg.MetadataValue.md("\n".join(
                f"{i + 1}. **{r.term}** ({r.category}) {r.trend_score:.1f}" for i, r in enumerate(board.head(10).itertuples()))),
        })
    return board


@dg.asset(deps=["fct_wiki_top_daily"], group_name="ml", compute_kind="python",
          description="General-interest Wikipedia articles breaking out vs their own history.")
def wiki_breakouts(context) -> pd.DataFrame:
    return score.wiki_breakouts()


@dg.asset(deps=["fct_youtube_view_growth"], group_name="ml", compute_kind="python",
          description="YouTube Shorts gaining views fastest (exported for the dashboard).")
def youtube_top_shorts(context) -> pd.DataFrame:
    df = score.youtube_top_shorts()
    context.add_output_metadata({"shorts": len(df)})
    return df


@dg.asset(deps=["stg_yt_video_meta", "fct_youtube_view_growth"], group_name="ml", compute_kind="python",
          description="Terms rising in YouTube Shorts titles, tags, hashtags and descriptions (works from day one).")
def youtube_rising_terms(context) -> pd.DataFrame:
    df = shorts_terms.youtube_rising_terms()
    context.add_output_metadata({
        "terms": len(df),
        "preview": dg.MetadataValue.md("\n".join(
            f"{i + 1}. **{r.term}** ({r.category}) {r.channels} channels" for i, r in enumerate(df.head(10).itertuples()))),
    })
    return df


@dg.asset(deps=["stg_posts", "stg_charts", *(table for table, _ in score.COUNT_TABLES.values())],
          group_name="ml", compute_kind="python",
          description="Rows collected per source (dashboard 'Data sources' panel).")
def source_counts(context) -> pd.DataFrame:
    df = score.source_counts()
    context.add_output_metadata({"sources": len(df)})
    return df


@dg.asset(deps=["stg_steam_players", "stg_twitch_games", "stg_steam_featured"],
          group_name="ml", compute_kind="python",
          description="Today's top games across Steam and Twitch (shown before trend scoring warms up).")
def games_now(context) -> pd.DataFrame:
    df = score.games_now()
    context.add_output_metadata({"games": len(df)})
    return df


@dg.asset(deps=["stg_steam_tracked", "stg_roblox_games"], group_name="ml", compute_kind="python",
          description="Smaller games and Roblox experiences growing fastest (big established games left out).")
def games_rising(context) -> pd.DataFrame:
    df = score.games_rising()
    context.add_output_metadata({"games": len(df)})
    return df


@dg.asset(deps=["stg_imgflip_templates", "stg_mastodon_tags", "stg_roblox_games"],
          group_name="ml", compute_kind="python",
          description="Today's top meme templates, Mastodon hashtags and Roblox games (shown while they warm up).")
def memes_now(context) -> pd.DataFrame:
    df = score.memes_now()
    context.add_output_metadata({"rows": len(df)})
    return df


@dg.asset(deps=[dg.AssetKey("stg_charts")], group_name="ml", compute_kind="python",
          description="Today's charts: movies, TV, music, podcasts, anime, books, apps, searches (shown from day one).")
def charts_now(context) -> pd.DataFrame:
    df = score.charts_now()
    context.add_output_metadata({"items": len(df)})
    return df


@dg.asset(deps=[leaderboard, games_now], group_name="enrich", compute_kind="python",
          description="Images and one-line context for the dashboard cards (Steam/Twitch art, YouTube "
                      "thumbnails, Wikipedia lead images). Cached, so the dashboard never calls an API.")
def term_visuals(context) -> pd.DataFrame:
    df = visuals.term_visuals(score._read)
    context.add_output_metadata({"terms": len(df), "with_image": int(df["image_url"].notna().sum())})
    return df


@dg.asset(deps=[leaderboard, "stg_roblox_games", "stg_posts", "stg_wiki_top"], group_name="ml", compute_kind="python",
          description="Trend scope: Roblox-native, adopted by Roblox, cross-platform, emerging or uncertain, with "
                      "Roblox momentum, cultural momentum and Roblox adoption (ml/scope.py). Never changes the leaderboard.")
def trend_scope(context) -> pd.DataFrame:
    as_of = score.default_as_of()
    marts = scope.run(scope.load_inputs(as_of), as_of)
    scope.write(marts)
    df = marts["trend_scope"]
    context.add_output_metadata({"topics": len(df), **({f"n_{k}": int(v) for k, v in df["scope"].value_counts().items()}
                                                        if len(df) else {})})
    return df


@dg.asset(deps=["stg_posts"], group_name="ml", compute_kind="python",
          description="Phrases spreading across accounts and categories, with a reason for every rejection "
                      "(ml/memes.py). Never changes the leaderboard.")
def meme_candidates(context) -> pd.DataFrame:
    df = memes.run()
    context.add_output_metadata({"topics": len(df), **{f"n_{k}": int(v) for k, v in df["status"].value_counts().items()}})
    return df


@dg.asset_check(asset=leaderboard, description="The pipeline should surface at least a few emerging terms.")
def leaderboard_not_empty(leaderboard: pd.DataFrame) -> dg.AssetCheckResult:
    return dg.AssetCheckResult(passed=len(leaderboard) >= 5, metadata={"terms": len(leaderboard)})


# ---------- jobs & schedules ----------

# Named jobs so nothing needs a `*` on the command line (Windows expands `*` into file names).
#   dagster job execute -m trendscope.definitions -j <name>
daily_job = dg.define_asset_job("daily_refresh", selection=dg.AssetSelection.all(),
                                description="Everything: ingest -> dbt build + tests -> ML.")
ingest_job = dg.define_asset_job("ingest_only", selection=dg.AssetSelection.groups("ingest"),
                                 description="Only call the APIs and land raw Parquet.")
transform_job = dg.define_asset_job("transform_and_score",
                                    selection=dg.AssetSelection.all() - dg.AssetSelection.groups("ingest"),
                                    description="dbt + ML on data already landed. No API calls.")
score_job = dg.define_asset_job("score_only", selection=dg.AssetSelection.groups("ml"),
                                description="Only the ML step, on the current warehouse.")

defs = dg.Definitions(
    assets=[reddit_posts, hn_posts, bsky_posts, youtube_shorts, steam_charts, twitch_games, roblox_games,
            imgflip_templates, mastodon_tags, wiki_pageviews, wiki_top, gtrends, gdelt_news,
            dbt_models, trend_scores, leaderboard, wiki_breakouts, youtube_top_shorts, youtube_rising_terms, source_counts, games_now, games_rising,
            memes_now, media_charts, charts_now, term_visuals, trend_scope, meme_candidates],
    asset_checks=[leaderboard_not_empty],
    jobs=[daily_job, ingest_job, transform_job, score_job],
    # Active when the Dagster daemon is running (e.g. `docker compose up`).
    # In GitHub Actions the same job is launched by cron instead.
    schedules=[dg.ScheduleDefinition(job=daily_job, cron_schedule="17 13 * * *",
                                     default_status=dg.DefaultScheduleStatus.RUNNING)],
    resources={"dbt": DbtCliResource(project_dir=dbt_project)},
)
