"""Wikipedia daily pageviews (Wikimedia REST API, free, no key).

Two feeds:
  * watchlist  - daily views for the articles listed in config, with history (backfills)
  * top        - the day's 1000 most-viewed English articles, for open-ended discovery
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from urllib.parse import quote

import pandas as pd

from ..config import categories
from .http import get_json

log = logging.getLogger(__name__)
BASE = "https://wikimedia.org/api/rest_v1/metrics/pageviews"
NOISE_PREFIXES = ("Special:", "Main_Page", "Wikipedia:", "File:", "Portal:", "Help:", "Talk:", "-")


def ingest_watchlist(days: int = 90) -> pd.DataFrame:
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days)
    rows = []
    for category, cfg in categories().items():
        for article in cfg.get("wikipedia", []):
            url = (f"{BASE}/per-article/en.wikipedia/all-access/user/{quote(article, safe='')}"
                   f"/daily/{start:%Y%m%d}/{end:%Y%m%d}")
            data = get_json(url, pause=0.2)
            for item in (data or {}).get("items", []):
                rows.append({
                    "date": pd.to_datetime(item["timestamp"][:8]).date(),
                    "source": "wikipedia",
                    "category": category,
                    "term": article.replace("_", " ").lower(),
                    "value": item["views"],
                })
    return pd.DataFrame(rows)


def ingest_top(days: int = 1) -> pd.DataFrame:
    rows = []
    for d in range(1, days + 1):
        day = date.today() - timedelta(days=d)
        data = get_json(f"{BASE}/top/en.wikipedia/all-access/{day:%Y/%m/%d}", pause=0.2)
        for item in ((data or {}).get("items") or [{}])[0].get("articles", []):
            if item["article"].startswith(NOISE_PREFIXES):
                continue
            rows.append({"date": day, "article": item["article"], "views": item["views"], "rank": item["rank"]})
    return pd.DataFrame(rows)
