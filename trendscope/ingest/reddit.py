"""Reddit post titles for discovery.

Uses OAuth (app-only) when REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET are set, which is
much more reliable from cloud runners like GitHub Actions. Falls back to the public
.json endpoints otherwise (fine on a laptop, often blocked from data-center IPs).
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

import pandas as pd
import requests

from ..config import USER_AGENT, categories
from .http import get_json

log = logging.getLogger(__name__)


def _oauth_token() -> str | None:
    cid, secret = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not (cid and secret):
        return None
    resp = requests.post(
        "https://www.reddit.com/api/v1/access_token",
        auth=(cid, secret),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_subreddit(sub: str, token: str | None, listing: str = "new", limit: int = 100) -> list[dict]:
    if token:
        url, headers = f"https://oauth.reddit.com/r/{sub}/{listing}", {"Authorization": f"bearer {token}"}
    else:
        url, headers = f"https://www.reddit.com/r/{sub}/{listing}.json", None
    params = {"limit": limit, "raw_json": 1}
    if listing == "top":
        params["t"] = "day"
    data = get_json(url, params=params, headers=headers)
    if not data:
        return []
    return [c["data"] for c in data.get("data", {}).get("children", [])]


def ingest() -> pd.DataFrame:
    token = _oauth_token()
    log.info("reddit: using %s", "OAuth" if token else "public JSON")
    rows = []
    for category, cfg in categories().items():
        for sub in cfg.get("subreddits", []):
            for listing in ("new", "top"):
                for p in fetch_subreddit(sub, token, listing):
                    rows.append({
                        "id": f"reddit_{p['id']}",
                        "source": "reddit",
                        "category": category,
                        "channel": sub,
                        "created_at": datetime.fromtimestamp(p["created_utc"], tz=timezone.utc),
                        "title": p.get("title", ""),
                        "body": (p.get("selftext") or "")[:500],
                        "score": p.get("score", 0),
                        "num_comments": p.get("num_comments", 0),
                        "url": "https://reddit.com" + p.get("permalink", ""),
                    })
    df = pd.DataFrame(rows)
    return df.drop_duplicates("id") if not df.empty else df
