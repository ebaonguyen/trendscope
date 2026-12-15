"""Bluesky posts via the AT Protocol search API (free).

Search needs a (free) account: set BSKY_HANDLE and BSKY_APP_PASSWORD
(Settings -> Privacy and security -> App passwords). Each category's
`bluesky_queries` from config are searched for recent posts.
"""
from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta

import pandas as pd
import requests

from ..config import USER_AGENT, categories
from .http import get_json

log = logging.getLogger(__name__)
PDS = "https://bsky.social/xrpc"


def _session_token() -> str | None:
    handle, pw = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not (handle and pw):
        return None
    r = requests.post(f"{PDS}/com.atproto.server.createSession",
                      json={"identifier": handle, "password": pw},
                      headers={"User-Agent": USER_AGENT}, timeout=30)
    r.raise_for_status()
    return r.json()["accessJwt"]


def _windows(backfill_days: int) -> list[tuple[str | None, str | None]]:
    """(since, until) pairs: just 'latest' normally, or one window per day when backfilling."""
    if not backfill_days:
        return [(None, None)]
    end = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    out = []
    for d in range(backfill_days, -1, -1):
        lo = end - timedelta(days=d)
        out.append((lo.strftime("%Y-%m-%dT%H:%M:%SZ"), (lo + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")))
    return out


def ingest(limit: int = 100, backfill_days: int = 0) -> pd.DataFrame:
    """Latest posts per query. With backfill_days, also one search per query per past day
    (~17 queries x 28 days = ~480 calls, well under Bluesky's 3,000 per 5 minutes)."""
    token = _session_token()
    if not token:
        log.warning("bluesky: BSKY_HANDLE / BSKY_APP_PASSWORD not set, skipping")
        return pd.DataFrame()
    headers = {"Authorization": f"Bearer {token}"}
    rows = []
    searches = [(c, q, since, until) for c, cfg in categories().items() for q in cfg.get("bluesky_queries", [])
                for since, until in _windows(backfill_days)]
    for category, q, since, until in searches:
        params = {"q": q, "sort": "latest", "limit": limit, "lang": "en"}
        if since:
            params.update(since=since, until=until)
        data = get_json(f"{PDS}/app.bsky.feed.searchPosts", headers=headers, pause=0.3, params=params)
        for p in (data or {}).get("posts", []):
            rec = p.get("record", {})
            rkey = p["uri"].rsplit("/", 1)[-1]
            created = pd.to_datetime(rec.get("createdAt") or p.get("indexedAt"), utc=True, errors="coerce")
            rows.append({
                "id": f"bsky_{p['cid']}",
                "source": "bluesky",
                "category": category,
                "channel": q,
                "created_at": created if pd.notna(created) else datetime.now(UTC),  # NaT is truthy, so no `or`
                "title": (rec.get("text") or "")[:300],
                "body": "",
                "score": int(p.get("likeCount", 0)) + int(p.get("repostCount", 0)),
                "num_comments": int(p.get("replyCount", 0)),
                "url": f"https://bsky.app/profile/{p['author']['handle']}/post/{rkey}",
            })
    df = pd.DataFrame(rows)
    return df.drop_duplicates("id") if not df.empty else df
