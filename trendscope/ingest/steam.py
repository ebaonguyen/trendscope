"""Steam: what people are playing and buying right now (no API key needed).

  * most played   ISteamChartsService/GetMostPlayedGames  -> top ~100 games by concurrent players
  * top sellers / new releases   store featuredcategories   -> chart positions
App names come from the store's appdetails endpoint and are cached in data/raw/steam_apps,
so each game is only looked up once.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

import pandas as pd

from ..config import RAW_DIR, load_config
from .http import get_json

log = logging.getLogger(__name__)
CHARTS = "https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/"
FEATURED = "https://store.steampowered.com/api/featuredcategories"
APPDETAILS = "https://store.steampowered.com/api/appdetails"
NEW_NAME_LOOKUPS = 60  # the store allows ~200 requests / 5 min; stay well under


def _cfg() -> dict:
    return load_config().get("games", {}).get("steam", {})


def _known_names() -> dict[int, str]:
    files = list((RAW_DIR / "steam_apps").glob("*.parquet"))
    if not files:
        return {}
    df = pd.concat([pd.read_parquet(f) for f in files])
    return dict(zip(df["appid"].astype(int), df["name"], strict=False))


def _lookup_name(appid: int) -> str | None:
    data = get_json(APPDETAILS, params={"appids": appid, "filters": "basic"}, pause=1.2)
    entry = (data or {}).get(str(appid), {})
    return entry.get("data", {}).get("name") if entry.get("success") else None


def ingest() -> dict[str, pd.DataFrame]:
    now = datetime.now(UTC)
    today = now.date()
    names = _known_names()
    new_names: dict[int, str] = {}

    # Chart positions from the store front page (names included).
    featured_rows = []
    data = get_json(FEATURED, params={"cc": "us", "l": "english"}) or {}
    for chart in _cfg().get("featured_lists", ["top_sellers", "new_releases"]):
        for rank, item in enumerate(data.get(chart, {}).get("items", []), start=1):
            featured_rows.append({"date": today, "chart": chart, "rank": rank,
                                  "appid": int(item["id"]), "name": item.get("name", "")})
            if item.get("name") and int(item["id"]) not in names:
                new_names[int(item["id"])] = item["name"]

    # Concurrent players for the most-played games.
    player_rows = []
    ranks = (get_json(CHARTS) or {}).get("response", {}).get("ranks", [])[: _cfg().get("most_played", 100)]
    lookups = 0
    for r in ranks:
        appid = int(r["appid"])
        name = names.get(appid) or new_names.get(appid)
        if name is None and lookups < NEW_NAME_LOOKUPS:
            lookups += 1
            name = _lookup_name(appid)
            if name:
                new_names[appid] = name
        player_rows.append({"date": today, "fetched_at": now, "appid": appid, "name": name,
                            # the charts API reports the day's peak; concurrent is often absent
                            "players": int(r.get("concurrent_in_game") or r.get("peak_in_game") or 0),
                            "peak_players": int(r.get("peak_in_game") or 0), "rank": int(r["rank"])})

    apps = pd.DataFrame([{"appid": a, "name": n} for a, n in new_names.items()])
    log.info("steam: %d most-played, %d chart rows, %d new names", len(player_rows), len(featured_rows), len(apps))
    return {"steam_players": pd.DataFrame(player_rows), "steam_featured": pd.DataFrame(featured_rows),
            "steam_apps": apps}
