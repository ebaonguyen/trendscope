"""Roblox experiences by live player count (public, no key).

Uses the explore API behind roblox.com/charts: `get-sorts` lists the home page charts
(e.g. "top-playing-now", "top-trending"), `get-sort-content` returns up to ~100 games of one
chart with their current `playerCount`. These endpoints are public but undocumented, so the
parser only relies on universeId / name / playerCount and skips anything else.
Breakout Roblox games ("Grow a Garden", "Steal a Brainrot") often drive meme formats.
"""
from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

import pandas as pd

from ..config import load_config
from .http import get_json

log = logging.getLogger(__name__)
EXPLORE = "https://apis.roblox.com/explore-api/v1"


def _cfg() -> dict:
    return load_config().get("games", {}).get("roblox", {})


def _games(payload: dict | None) -> list[dict]:
    return [g for g in (payload or {}).get("games", []) or []
            if isinstance(g, dict) and g.get("universeId") and g.get("playerCount") is not None]


def ingest() -> pd.DataFrame:
    now = datetime.now(UTC)
    params = {"sessionId": str(uuid.uuid4()), "device": "computer", "country": "all"}
    charts: dict[str, list[dict]] = {}
    for sort_id in _cfg().get("sorts", ["top-playing-now", "top-trending"]):
        charts[sort_id] = _games(get_json(f"{EXPLORE}/get-sort-content", params={**params, "sortId": sort_id}))
    if not any(charts.values()):  # fall back to whatever the home page sorts include
        for s in (get_json(f"{EXPLORE}/get-sorts", params=params) or {}).get("sorts", []) or []:
            if s.get("sortId") and _games(s):
                charts[s["sortId"]] = _games(s)

    best: dict[int, dict] = {}
    for sort_id, games in charts.items():
        for rank, g in enumerate(games, start=1):
            uid = int(g["universeId"])
            row = best.setdefault(uid, {"date": now.date(), "fetched_at": now, "universe_id": uid,
                                        "name": g.get("name", ""), "players": int(g["playerCount"]),
                                        "chart": sort_id, "rank": rank})
            row["players"] = max(row["players"], int(g["playerCount"]))
    log.info("roblox: %d games from %d charts", len(best), sum(bool(v) for v in charts.values()))
    return pd.DataFrame(list(best.values()))
