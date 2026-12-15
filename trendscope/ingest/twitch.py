"""Twitch Helix API: which games people are watching (free app credentials).

Set TWITCH_CLIENT_ID and TWITCH_CLIENT_SECRET (dev.twitch.tv/console -> Register Your Application).
Viewers per game = sum of viewers across that game's top 100 live streams, which covers
nearly all of its audience.
"""
from __future__ import annotations

import logging
import os
from datetime import UTC, datetime

import pandas as pd
import requests

from ..config import USER_AGENT, load_config
from .http import get_json

log = logging.getLogger(__name__)
HELIX = "https://api.twitch.tv/helix"


def _token(cid: str, secret: str) -> str:
    r = requests.post("https://id.twitch.tv/oauth2/token", timeout=30, headers={"User-Agent": USER_AGENT},
                      params={"client_id": cid, "client_secret": secret, "grant_type": "client_credentials"})
    r.raise_for_status()
    return r.json()["access_token"]


def ingest() -> pd.DataFrame:
    cid, secret = os.environ.get("TWITCH_CLIENT_ID"), os.environ.get("TWITCH_CLIENT_SECRET")
    if not (cid and secret):
        log.warning("twitch: TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET not set, skipping")
        return pd.DataFrame()
    headers = {"Client-Id": cid, "Authorization": f"Bearer {_token(cid, secret)}"}
    top_n = load_config().get("games", {}).get("twitch", {}).get("top_games", 50)
    now = datetime.now(UTC)

    games = (get_json(f"{HELIX}/games/top", headers=headers, params={"first": min(top_n, 100)}, pause=0.1)
             or {}).get("data", [])
    rows = []
    for rank, g in enumerate(games, start=1):
        streams = (get_json(f"{HELIX}/streams", headers=headers, params={"game_id": g["id"], "first": 100},
                            pause=0.1) or {}).get("data", [])
        rows.append({"date": now.date(), "fetched_at": now, "game_id": g["id"], "name": g["name"],
                     "viewers": sum(int(s.get("viewer_count", 0)) for s in streams),
                     "live_channels": len(streams), "rank": rank})
    log.info("twitch: %d games", len(rows))
    return pd.DataFrame(rows)
