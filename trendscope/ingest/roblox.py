"""Roblox experiences by live player count (public, no key).

Uses the explore API behind roblox.com/charts: `get-sorts` lists the home page charts
(e.g. "top-playing-now", "top-trending", "up-and-coming"), `get-sort-content` returns up to ~100
games of one chart with their current `playerCount`. These endpoints are public but undocumented,
so the parser only relies on universeId / name / playerCount and skips anything else.

To measure growth (not just size), every experience seen on a chart in the last `watch_days` keeps
being tracked after it drops off, and all of them get exact numbers from the public games API
(games.roblox.com/v1/games): live players, total visits, favorites, the date it was created, its creator
(user or group id, so copycats from one developer count once) and the start of its description.
Breakout Roblox games ("Grow a Garden", "Steal a Brainrot") often drive meme formats.
"""
from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

import pandas as pd

from .. import storage
from ..config import load_config
from .http import get_json

log = logging.getLogger(__name__)
EXPLORE = "https://apis.roblox.com/explore-api/v1"
GAMES = "https://games.roblox.com/v1/games"
DEFAULT_SORTS = ["top-playing-now", "top-trending", "up-and-coming"]
# Charts found on the home page whose id contains one of these are also read (sort ids change now and then).
DISCOVER = ("trending", "up-and-coming", "rising", "new", "popular")
BATCH = 50  # universe ids per games API call
DESCRIPTION_CHARS = 500  # enough for the phrases; descriptions are often long keyword lists


def _cfg() -> dict:
    return load_config().get("games", {}).get("roblox", {})


def _games(payload: dict | None) -> list[dict]:
    return [g for g in (payload or {}).get("games", []) or []
            if isinstance(g, dict) and g.get("universeId") and g.get("playerCount") is not None]


def _watchlist(days: int, today) -> set[int]:
    """Experiences seen in the last `days` runs, so a game keeps its history after it leaves a chart."""
    ids: set[int] = set()
    for d, path in storage.run_files("roblox_games").items():
        if d >= today - timedelta(days=days):
            ids.update(int(u) for u in pd.read_parquet(path, columns=["universe_id"])["universe_id"])
    return ids


def _details(ids: list[int]) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for i in range(0, len(ids), BATCH):
        data = get_json(GAMES, params={"universeIds": ",".join(map(str, ids[i:i + BATCH]))}, pause=0.5)
        for g in (data or {}).get("data", []) or []:
            if isinstance(g, dict) and g.get("id"):
                out[int(g["id"])] = g
    return out


def ingest() -> pd.DataFrame:
    now = datetime.now(UTC)
    cfg = _cfg()
    params = {"sessionId": str(uuid.uuid4()), "device": "computer", "country": "all"}
    home = (get_json(f"{EXPLORE}/get-sorts", params=params) or {}).get("sorts", []) or []
    sort_ids = list(dict.fromkeys(cfg.get("sorts", DEFAULT_SORTS) + [
        s["sortId"] for s in home if s.get("sortId") and any(k in s["sortId"].lower() for k in DISCOVER)]))
    charts: dict[str, list[dict]] = {}
    for sort_id in sort_ids:
        charts[sort_id] = _games(get_json(f"{EXPLORE}/get-sort-content", params={**params, "sortId": sort_id}))
    if not any(charts.values()):  # fall back to whatever the home page sorts include
        for s in home:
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

    watch = _watchlist(cfg.get("watch_days", 21), now.date()) - set(best)
    watch = sorted(watch)[: cfg.get("max_watch", 600)]
    details = _details(sorted(best) + watch) if cfg.get("details", True) else {}
    for uid in watch:
        if uid in details:
            best[uid] = {"date": now.date(), "fetched_at": now, "universe_id": uid,
                         "name": details[uid].get("name", ""), "players": None, "chart": "watchlist", "rank": None}
    for uid, row in best.items():
        d = details.get(uid)
        if not d:
            continue
        if d.get("playing") is not None:
            row["players"] = int(d["playing"])
        row["name"] = d.get("name") or row["name"]
        row["visits"] = d.get("visits")
        row["favorites"] = d.get("favoritedCount")
        row["created"] = pd.to_datetime(d.get("created"), utc=True, errors="coerce")
        # For trend scope (ml/scope.py): who made it (copycats from one developer are one adopter) and what it says.
        creator = d.get("creator") if isinstance(d.get("creator"), dict) else {}
        row["creator_id"] = creator.get("id")
        row["creator_name"] = creator.get("name")
        row["creator_type"] = creator.get("type")
        row["genre"] = d.get("genre")
        row["description"] = (d.get("description") or "")[:DESCRIPTION_CHARS] or None
    rows = [r for r in best.values() if r["players"] is not None]
    log.info("roblox: %d games from %d charts, %d watched, %d with details",
             len(rows), sum(bool(v) for v in charts.values()), len(watch), len(details))
    return pd.DataFrame(rows)
