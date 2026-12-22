"""Raw storage: append-only daily Parquet files (the 'landing zone').

  data/raw/<dataset>/<YYYY-MM-DD>.parquet   one file per dataset per run day
  data/raw/<dataset>/_schema.parquet        empty file with the column types, so dbt
                                            can read a dataset before its first rows land
  data/warehouse.duckdb                     built by dbt from data/raw (not committed)
  data/marts/<table>.parquet                small exports the dashboard reads (committed)
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .config import MARTS_DIR, RAW_DIR

_POST = pa.schema([
    ("id", pa.string()), ("source", pa.string()), ("category", pa.string()), ("channel", pa.string()),
    ("created_at", pa.timestamp("us", tz="UTC")), ("title", pa.string()), ("body", pa.string()),
    ("score", pa.int64()), ("num_comments", pa.int64()), ("url", pa.string()),
])
_SIGNAL = [("date", pa.date32()), ("source", pa.string()), ("category", pa.string()),
           ("term", pa.string()), ("value", pa.float64())]

SCHEMAS: dict[str, pa.Schema] = {
    "reddit_posts": _POST,
    "hn_posts": _POST,
    "bsky_posts": _POST,
    "youtube_posts": _POST,
    "yt_video_stats": pa.schema([("video_id", pa.string()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                                 ("views", pa.int64()), ("likes", pa.int64()), ("comments", pa.int64())]),
    "yt_video_meta": pa.schema([("video_id", pa.string()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                                ("published_at", pa.timestamp("us", tz="UTC")), ("category", pa.string()),
                                ("channel", pa.string()), ("title", pa.string()), ("tags", pa.list_(pa.string())),
                                ("hashtags", pa.list_(pa.string())), ("description", pa.string()),
                                ("language", pa.string())]),
    "steam_players": pa.schema([("date", pa.date32()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                                ("appid", pa.int64()), ("name", pa.string()), ("players", pa.int64()),
                                ("peak_players", pa.int64()), ("rank", pa.int64())]),
    "steam_featured": pa.schema([("date", pa.date32()), ("chart", pa.string()), ("rank", pa.int64()),
                                 ("appid", pa.int64()), ("name", pa.string())]),
    "steam_apps": pa.schema([("appid", pa.int64()), ("name", pa.string())]),
    # Current players (one snapshot per run) for a wider set than the top 100: popular new releases,
    # top sellers, and every game seen in the last few weeks, so smaller games' growth is measurable.
    "steam_tracked": pa.schema([("date", pa.date32()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                                ("appid", pa.int64()), ("name", pa.string()), ("players", pa.int64()),
                                ("lists", pa.string()), ("released", pa.string())]),
    "twitch_games": pa.schema([("date", pa.date32()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                               ("game_id", pa.string()), ("name", pa.string()), ("viewers", pa.int64()),
                               ("live_channels", pa.int64()), ("rank", pa.int64())]),
    "charts": pa.schema([("date", pa.date32()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                         ("source", pa.string()), ("chart", pa.string()), ("category", pa.string()),
                         ("rank", pa.int64()), ("title", pa.string()), ("creator", pa.string()),
                         ("value", pa.float64()), ("url", pa.string()), ("image_url", pa.string())]),
    "imgflip_templates": pa.schema([("date", pa.date32()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                                    ("template_id", pa.string()), ("name", pa.string()), ("rank", pa.int64()),
                                    ("captions", pa.int64()), ("url", pa.string())]),
    "mastodon_tags": pa.schema([("date", pa.date32()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                                ("instance", pa.string()), ("tag", pa.string()), ("uses", pa.int64()),
                                ("accounts", pa.int64())]),
    "roblox_games": pa.schema([("date", pa.date32()), ("fetched_at", pa.timestamp("us", tz="UTC")),
                               ("universe_id", pa.int64()), ("name", pa.string()), ("players", pa.int64()),
                               ("chart", pa.string()), ("rank", pa.int64()), ("visits", pa.int64()),
                               ("favorites", pa.int64()), ("created", pa.timestamp("us", tz="UTC")),
                               # added Dec 2026 for trend scope; null in older files
                               ("creator_id", pa.int64()), ("creator_name", pa.string()),
                               ("creator_type", pa.string()), ("genre", pa.string()), ("description", pa.string())]),
    "wiki_pageviews": pa.schema(_SIGNAL),
    "wiki_top": pa.schema([("date", pa.date32()), ("article", pa.string()),
                           ("views", pa.int64()), ("rank", pa.int64())]),
    "gtrends": pa.schema(_SIGNAL + [("fetched_at", pa.timestamp("us", tz="UTC"))]),
    # GDELT news articles per day for watchlist terms (value), and all articles GDELT saw that day (total).
    "gdelt_news": pa.schema(_SIGNAL + [("total", pa.float64()), ("fetched_at", pa.timestamp("us", tz="UTC"))]),
    # Google Trends lookups made only to double-check discovered terms. Kept apart from
    # `gtrends` so a check can never turn into a second source "agreeing" with itself.
    "gtrends_confirm": pa.schema(_SIGNAL + [("fetched_at", pa.timestamp("us", tz="UTC"))]),
}


def posts_frame(rows: list[dict]) -> pd.DataFrame:
    """Post rows from any discovery source as a DataFrame, one row per id (columns always present)."""
    return pd.DataFrame(rows, columns=_POST.names).drop_duplicates("id")


def ensure_schemas() -> None:
    for name, schema in SCHEMAS.items():
        path = RAW_DIR / name / "_schema.parquet"
        # rewrite when columns were added, so dbt can select them before the first rows land
        if not path.exists() or pq.read_schema(path).names != schema.names:
            path.parent.mkdir(parents=True, exist_ok=True)
            pa.Table.from_pylist([], schema=schema).to_pandas().to_parquet(path, index=False)


def _conform(dataset: str, df: pd.DataFrame) -> pd.DataFrame:
    schema = SCHEMAS[dataset]
    # missing columns (e.g. a newly added one) start as nulls: reindex would make them float NaN,
    # which can't be cast to a timestamp
    df = df.reindex(columns=schema.names).astype({c: object for c in schema.names if c not in df.columns})
    # safe=False: APIs return nanosecond timestamps; microseconds are plenty.
    return pa.Table.from_pandas(df, preserve_index=False).cast(schema, safe=False).to_pandas()


def write_raw(dataset: str, df: pd.DataFrame, run_date: date | None = None) -> Path | None:
    if df is None or df.empty:
        return None
    df = _conform(dataset, df)
    out = RAW_DIR / dataset / f"{(run_date or date.today()).isoformat()}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():  # re-running the same day merges instead of clobbering
        df = pd.concat([pd.read_parquet(out), df], ignore_index=True).drop_duplicates()
    df.to_parquet(out, index=False)
    return out


def run_files(dataset: str) -> dict[date, Path]:
    """The dataset's daily files by run date, oldest first."""
    files = (p for p in (RAW_DIR / dataset).glob("*.parquet") if p.name != "_schema.parquet")
    return dict(sorted((date.fromisoformat(p.stem), p) for p in files))


def fetch_days(dataset: str, first_run: int, normal: int) -> int:
    """Days of history to request: `first_run` for a new dataset, otherwise every day since the
    last saved run (at least `normal`, at most `first_run`), so missed daily runs are backfilled."""
    dates = run_files(dataset)
    if not dates:
        return first_run
    return min(first_run, max(normal, (date.today() - max(dates)).days + 1))


def write_mart(table: str, df: pd.DataFrame) -> Path:
    MARTS_DIR.mkdir(parents=True, exist_ok=True)
    out = MARTS_DIR / f"{table}.parquet"
    df.to_parquet(out, index=False)
    return out
