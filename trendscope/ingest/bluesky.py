"""Bluesky posts via the AT Protocol search API (free).

Search needs a (free) account: set BSKY_HANDLE and BSKY_APP_PASSWORD
(Settings -> Privacy and security -> App passwords). Each category's
`bluesky_queries` from config are searched for recent posts.
"""
from __future__ import annotations

import logging
import os
from datetime import UTC, datetime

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


def ingest(limit: int = 100) -> pd.DataFrame:
    token = _session_token()
    if not token:
        log.warning("bluesky: BSKY_HANDLE / BSKY_APP_PASSWORD not set, skipping")
        return pd.DataFrame()
    headers = {"Authorization": f"Bearer {token}"}
    rows = []
    for category, cfg in categories().items():
        for q in cfg.get("bluesky_queries", []):
            data = get_json(f"{PDS}/app.bsky.feed.searchPosts", headers=headers, pause=0.5,
                            params={"q": q, "sort": "latest", "limit": limit, "lang": "en"})
            for p in (data or {}).get("posts", []):
                rec = p.get("record", {})
                rkey = p["uri"].rsplit("/", 1)[-1]
                rows.append({
                    "id": f"bsky_{p['cid']}",
                    "source": "bluesky",
                    "category": category,
                    "channel": q,
                    "created_at": pd.to_datetime(rec.get("createdAt") or p.get("indexedAt"), utc=True,
                                                 errors="coerce") or datetime.now(UTC),
                    "title": (rec.get("text") or "")[:300],
                    "body": "",
                    "score": int(p.get("likeCount", 0)) + int(p.get("repostCount", 0)),
                    "num_comments": int(p.get("replyCount", 0)),
                    "url": f"https://bsky.app/profile/{p['author']['handle']}/post/{rkey}",
                })
    df = pd.DataFrame(rows)
    return df.drop_duplicates("id") if not df.empty else df
