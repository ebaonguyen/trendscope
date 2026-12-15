"""Hacker News story titles via the free Algolia API (no key, supports backfill)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

from ..config import load_config
from .http import get_json

API = "https://hn.algolia.com/api/v1/search_by_date"


def ingest(days: int = 1) -> pd.DataFrame:
    category = load_config().get("hackernews", {}).get("category", "tech_gadgets")
    end = datetime.now(timezone.utc)
    rows = []
    # Walk day by day so each request stays under the 1000-hit page cap.
    for d in range(days):
        hi, lo = end - timedelta(days=d), end - timedelta(days=d + 1)
        for page in range(3):
            data = get_json(API, params={
                "tags": "story",
                "numericFilters": f"created_at_i>{int(lo.timestamp())},created_at_i<={int(hi.timestamp())}",
                "hitsPerPage": 1000,
                "page": page,
            }, pause=0.3)
            hits = (data or {}).get("hits", [])
            for h in hits:
                rows.append({
                    "id": f"hn_{h['objectID']}",
                    "source": "hackernews",
                    "category": category,
                    "channel": "hackernews",
                    "created_at": datetime.fromtimestamp(h["created_at_i"], tz=timezone.utc),
                    "title": h.get("title") or "",
                    "body": "",
                    "score": h.get("points") or 0,
                    "num_comments": h.get("num_comments") or 0,
                    "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                })
            if not data or page + 1 >= data.get("nbPages", 0):
                break
    df = pd.DataFrame(rows)
    return df.drop_duplicates("id") if not df.empty else df
