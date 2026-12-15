"""YouTube Shorts via the YouTube Data API v3 (free key, 10,000 quota units/day).

Quota budget per run (well under the daily 10k):
  * search.list   100 units each -> one per `youtube_queries` entry (~19 total = ~1,900)
  * videos.list     1 unit per 50 ids -> stats for new videos + re-checks of the last 7 days
  * mostPopular     1 unit -> what's trending on YouTube in the US right now

Two outputs:
  * youtube posts   (titles as discovery text, same shape as Reddit/HN/Bluesky)
  * yt_video_stats  (a views/likes snapshot per video per run, so dbt can compute view growth)
"""
from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta

import pandas as pd

from ..config import RAW_DIR, categories
from .http import get_json

log = logging.getLogger(__name__)
API = "https://www.googleapis.com/youtube/v3"
MAX_SEARCHES = 40  # hard cap: 40 x 100 units = 4,000, so a config typo can't burn the quota


def _key() -> str | None:
    return os.environ.get("YOUTUBE_API_KEY")


def _search_shorts(key: str, query: str, since: datetime) -> list[str]:
    data = get_json(f"{API}/search", pause=0.2, params={
        "key": key, "part": "id", "type": "video", "q": f"{query} #shorts",
        "videoDuration": "short",          # under 4 minutes; #shorts narrows it to Shorts
        "order": "viewCount", "publishedAfter": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "maxResults": 50, "regionCode": "US", "relevanceLanguage": "en",
    })
    return [i["id"]["videoId"] for i in (data or {}).get("items", []) if i.get("id", {}).get("videoId")]


def _videos(key: str, ids: list[str] | None = None, chart: str | None = None) -> list[dict]:
    out = []
    if chart:
        data = get_json(f"{API}/videos", pause=0.2, params={
            "key": key, "part": "snippet,statistics,contentDetails", "chart": chart,
            "regionCode": "US", "maxResults": 50})
        return (data or {}).get("items", [])
    for i in range(0, len(ids or []), 50):
        data = get_json(f"{API}/videos", pause=0.2, params={
            "key": key, "part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50])})
        out.extend((data or {}).get("items", []))
    return out


def _recent_ids(days: int = 7) -> list[str]:
    """Videos we already know about from the last week, to re-check their view counts."""
    files = sorted((RAW_DIR / "youtube_posts").glob("2*.parquet"))[-days:]
    if not files:
        return []
    df = pd.concat([pd.read_parquet(f, columns=["id"]) for f in files])
    return sorted({i.removeprefix("yt_") for i in df["id"]})


def ingest() -> tuple[pd.DataFrame, pd.DataFrame]:
    key = _key()
    if not key:
        log.warning("youtube: YOUTUBE_API_KEY not set, skipping")
        return pd.DataFrame(), pd.DataFrame()
    now = datetime.now(UTC)
    since = now - timedelta(days=2)

    found: dict[str, str] = {}  # video id -> category
    searches = [(c, q) for c, cfg in categories().items() for q in cfg.get("youtube_queries", [])]
    for category, q in searches[:MAX_SEARCHES]:
        for vid in _search_shorts(key, q, since):
            found.setdefault(vid, category)

    videos = _videos(key, ids=sorted(set(found) | set(_recent_ids())))
    trending = _videos(key, chart="mostPopular")

    posts, stats = [], []
    for v, category in [(v, found.get(v["id"])) for v in videos] + [(v, "trending") for v in trending]:
        sn, st = v.get("snippet", {}), v.get("statistics", {})
        stats.append({"video_id": v["id"], "fetched_at": now,
                      "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                      "comments": int(st.get("commentCount", 0))})
        if category is None:  # a re-check of an older video: stats only
            continue
        posts.append({
            "id": f"yt_{v['id']}",
            "source": "youtube",
            "category": category,
            "channel": sn.get("channelTitle", ""),
            "created_at": pd.to_datetime(sn.get("publishedAt"), utc=True),
            "title": sn.get("title", ""),
            "body": " | ".join(sn.get("tags", [])[:15]) + " | " + (sn.get("description") or "")[:200],  # " | " keeps phrases in one tag
            "score": int(st.get("viewCount", 0)),
            "num_comments": int(st.get("commentCount", 0)),
            "url": f"https://www.youtube.com/shorts/{v['id']}",
        })
    log.info("youtube: %d searches, %d posts, %d stat snapshots", min(len(searches), MAX_SEARCHES),
             len(posts), len(stats))
    p = pd.DataFrame(posts)
    return (p.drop_duplicates("id") if not p.empty else p), pd.DataFrame(stats).drop_duplicates("video_id")
