"""Steam: what people are playing and buying right now (no API key needed).

  * most played   ISteamChartsService/GetMostPlayedGames  -> top ~100 games by concurrent players
  * top sellers / new releases   store featuredcategories   -> chart positions
  * tracked      ISteamUserStats/GetNumberOfCurrentPlayers -> current players for a wider set: the top 100,
                 store search "popular new releases" and "top sellers", the featured lists, and every game
                 tracked in the last `watch_days`, so smaller games that are growing can be measured
App names come from the store's appdetails endpoint and are cached in data/raw/steam_apps,
so each game is only looked up once.
"""
from __future__ import annotations

import html
import logging
import re
from datetime import UTC, datetime, timedelta

import pandas as pd

from .. import storage
from ..config import RAW_DIR, load_config
from .http import get_json

log = logging.getLogger(__name__)
CHARTS = "https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/"
FEATURED = "https://store.steampowered.com/api/featuredcategories"
APPDETAILS = "https://store.steampowered.com/api/appdetails"
SEARCH = "https://store.steampowered.com/search/results/"
CURRENT = "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
# One search result row: <a ... data-ds-appid="123" ...> ... <span class="title">Name</span> ...
#   <div class="search_released ...">Dec 3, 2026</div>
_ROW = re.compile(r'<a[^>]*data-ds-appid="(\d+)[^"]*"(.*?)</a>', re.S)
_TITLE = re.compile(r'<span class="title">(.*?)</span>', re.S)
_RELEASED = re.compile(r'<div class="search_released[^"]*">\s*(.*?)\s*</div>', re.S)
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


def _search(filter_: str, count: int) -> list[dict]:
    """Store search results (e.g. popularnew, topsellers) as [{appid, name, released}]."""
    data = get_json(SEARCH, params={"filter": filter_, "infinite": 1, "count": count, "start": 0,
                                    "cc": "us", "l": "english", "category1": 998})  # 998 = games only
    out = []
    for appid, body in _ROW.findall((data or {}).get("results_html", "") or ""):
        title, released = _TITLE.search(body), _RELEASED.search(body)
        out.append({"appid": int(appid), "name": html.unescape(title.group(1)).strip() if title else None,
                    "released": html.unescape(released.group(1)).strip() if released else None})
    return out


def _watchlist(days: int, today) -> set[int]:
    ids: set[int] = set()
    for d, path in storage.run_files("steam_tracked").items():
        if d >= today - timedelta(days=days):
            ids.update(int(a) for a in pd.read_parquet(path, columns=["appid"])["appid"])
    return ids


def _current_players(appid: int) -> int | None:
    resp = (get_json(CURRENT, params={"appid": appid}, pause=0.2, retries=2) or {}).get("response", {})
    return int(resp["player_count"]) if resp.get("result") == 1 and "player_count" in resp else None


def track(now: datetime, names: dict[int, str], top: list[int], featured: list[dict]) -> pd.DataFrame:
    """Current players for every candidate game. `names` is filled in with names found on the way."""
    cfg = _cfg().get("tracked", {})
    lists: dict[int, set[str]] = {}
    released: dict[int, str] = {}

    def add(appid: int, list_name: str):
        lists.setdefault(appid, set()).add(list_name)

    for appid in top:
        add(appid, "most_played")
    for r in featured:
        add(r["appid"], r["chart"])
    for filter_ in cfg.get("search", ["popularnew", "topsellers"]):
        for r in _search(filter_, cfg.get("search_count", 100)):
            add(r["appid"], filter_)
            if r["name"] and r["appid"] not in names:
                names[r["appid"]] = r["name"]
            if r["released"]:
                released[r["appid"]] = r["released"]
    for appid in sorted(_watchlist(cfg.get("watch_days", 21), now.date()) - set(lists)):
        add(appid, "watchlist")
    ids = list(lists)[: cfg.get("max_games", 500)]
    rows = []
    for appid in ids:
        players = _current_players(appid)
        if players is not None:
            rows.append({"date": now.date(), "fetched_at": now, "appid": appid, "name": names.get(appid),
                         "players": players, "lists": ",".join(sorted(lists[appid])),
                         "released": released.get(appid)})
    log.info("steam: current players for %d of %d tracked games", len(rows), len(ids))
    return pd.DataFrame(rows)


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

    tracked = pd.DataFrame()
    if _cfg().get("tracked", {}).get("enabled", True):
        try:  # best-effort: a failure here shouldn't lose today's top-100 snapshot
            known = {**names, **new_names}
            tracked = track(now, known, [r["appid"] for r in player_rows], featured_rows)
            new_names.update({a: n for a, n in known.items() if a not in names and n})
        except Exception as e:  # noqa: BLE001
            log.warning("steam: tracking extra games failed: %s", e)

    apps = pd.DataFrame([{"appid": a, "name": n} for a, n in new_names.items()])
    log.info("steam: %d most-played, %d chart rows, %d new names", len(player_rows), len(featured_rows), len(apps))
    return {"steam_players": pd.DataFrame(player_rows), "steam_featured": pd.DataFrame(featured_rows),
            "steam_apps": apps, "steam_tracked": tracked}
