from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("TRENDSCOPE_ROOT", Path(__file__).resolve().parents[1]))
REPO_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "sources.yaml"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
MARTS_DIR = DATA_DIR / "marts"
WAREHOUSE = Path(os.environ.get("TRENDSCOPE_WAREHOUSE", DATA_DIR / "warehouse.duckdb"))
DBT_DIR = REPO_DIR / "dbt"

# dbt runs as a subprocess and reads these to find the data and this package.
os.environ.setdefault("TRENDSCOPE_DATA", str(DATA_DIR.resolve()))
os.environ.setdefault("TRENDSCOPE_REPO", str(REPO_DIR))

# Reddit, Wikimedia and Bluesky all ask API clients for a descriptive User-Agent.
USER_AGENT = os.environ.get(
    "TRENDSCOPE_USER_AGENT", "trendscope/0.2 (open-source trend detection pipeline)"
)


# Sources from trendscope/ingest/charts.py (also listed in dbt/models/schema.yml's accepted_values test).
CHART_SOURCES = ("tmdb", "trakt", "lastfm", "apple_music", "apple_podcasts", "apple_apps", "anilist", "openlibrary",
                 "google_trending", "bluesky_trending", "mastodon_links", "polymarket", "nyt")
# Chart sources that measure talk or bets rather than people searching, reading, watching or playing,
# so they count as buzz, not demand, in the leaderboard's evidence label.
BUZZ_CHART_SOURCES = ("bluesky_trending", "mastodon_links", "polymarket")


@lru_cache
def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def categories() -> dict[str, dict]:
    return load_config()["categories"]


def detection() -> dict:
    return load_config()["detection"]
