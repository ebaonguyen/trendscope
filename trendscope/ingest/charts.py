"""Ranked "what's hot today" charts for media, apps and searches (free APIs).

  source            key                 chart(s)                                    value
  apple_music       none                Apple Music most played songs + albums     rank
  apple_podcasts    none                Apple Podcasts top shows                   rank
  apple_apps        none                App Store top free apps                    rank
  anilist           none                trending anime                             AniList trending score
  openlibrary       none                books trending today                       rank
  google_trending   none                Google "Trending now" searches (RSS)       approx. searches
  tmdb              TMDB_API_KEY        trending movies + TV today                 TMDB popularity
  trakt             TRAKT_CLIENT_ID     trending movies + shows                    people watching now
  lastfm            LASTFM_API_KEY      top tracks (country) + top artists         rank

Rank-only charts store value = None; dbt turns rank into a score (climbing = rising).
None of these can look back in time, so each source warms up for 10 daily runs.
"""
from __future__ import annotations

import logging
import os
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import pandas as pd

from ..config import load_config
from .http import _session, get_json

log = logging.getLogger(__name__)
MEDIA = "media_entertainment"


def _cfg() -> dict:
    return {"size": 50, "country": "us", "lastfm_country": "united states", **load_config().get("charts", {})}


def _row(source, chart, rank, title, creator=None, value=None, url=None, image=None, category=MEDIA):
    return {"source": source, "chart": chart, "category": category, "rank": rank, "title": title,
            "creator": creator, "value": value, "url": url, "image_url": image}


def apple(c: dict) -> list[dict]:
    feeds = [("apple_music", "music/most-played", "songs", MEDIA), ("apple_music", "music/most-played", "albums", MEDIA),
             ("apple_podcasts", "podcasts/top", "podcasts", MEDIA), ("apple_apps", "apps/top-free", "apps", "apps")]
    rows = []
    for source, path, kind, cat in feeds:
        url = f"https://rss.marketingtools.apple.com/api/v2/{c['country']}/{path}/{min(c['size'], 100)}/{kind}.json"
        for i, r in enumerate((get_json(url, pause=0.5) or {}).get("feed", {}).get("results", []), start=1):
            rows.append(_row(source, kind, i, r["name"], r.get("artistName"), None, r.get("url"),
                             r.get("artworkUrl100"), cat))
    return rows


def anilist(c: dict) -> list[dict]:
    query = """query ($n: Int) { Page(perPage: $n) { media(type: ANIME, sort: TRENDING_DESC, isAdult: false) {
               title { english romaji } trending siteUrl coverImage { medium } } } }"""
    data = get_json("https://graphql.anilist.co", json={"query": query, "variables": {"n": min(c["size"], 50)}})
    media = ((data or {}).get("data") or {}).get("Page", {}).get("media", [])
    return [_row("anilist", "anime", i, m["title"]["english"] or m["title"]["romaji"], None, m.get("trending"),
                 m.get("siteUrl"), (m.get("coverImage") or {}).get("medium")) for i, m in enumerate(media, start=1)]


def openlibrary(c: dict) -> list[dict]:
    works = (get_json("https://openlibrary.org/trending/daily.json", params={"limit": c["size"]}) or {}).get("works", [])
    return [_row("openlibrary", "books", i, w["title"], ", ".join(w.get("author_name", [])[:2]) or None, None,
                 f"https://openlibrary.org{w['key']}",
                 f"https://covers.openlibrary.org/b/id/{w['cover_i']}-M.jpg" if w.get("cover_i") else None)
            for i, w in enumerate(works[: c["size"]], start=1)]


def google_trending(c: dict) -> list[dict]:
    resp = _session.get("https://trends.google.com/trending/rss", params={"geo": c["country"].upper()}, timeout=30)
    resp.raise_for_status()
    ns = {"ht": "https://trends.google.com/trending/rss"}
    rows = []
    for i, item in enumerate(ET.fromstring(resp.content).iter("item"), start=1):
        traffic = (item.findtext("ht:approx_traffic", "", ns) or "").replace(",", "").rstrip("+")
        rows.append(_row("google_trending", "searches", i, item.findtext("title"), None,
                         float(traffic) if traffic.isdigit() else None, None,
                         item.findtext("ht:picture", None, ns), "search_trends"))
    return rows


def tmdb(c: dict) -> list[dict]:
    key = os.environ.get("TMDB_API_KEY")
    if not key:
        log.warning("charts: TMDB_API_KEY not set, skipping TMDB")
        return []
    rows = []
    for kind in ("movie", "tv"):
        data = get_json(f"https://api.themoviedb.org/3/trending/{kind}/day", params={"api_key": key}) or {}
        for i, r in enumerate(data.get("results", [])[: c["size"]], start=1):
            rows.append(_row("tmdb", kind, i, r.get("title") or r.get("name"), None, r.get("popularity"),
                             f"https://www.themoviedb.org/{kind}/{r['id']}",
                             f"https://image.tmdb.org/t/p/w185{r['poster_path']}" if r.get("poster_path") else None))
    return rows


def trakt(c: dict) -> list[dict]:
    key = os.environ.get("TRAKT_CLIENT_ID")
    if not key:
        log.warning("charts: TRAKT_CLIENT_ID not set, skipping Trakt")
        return []
    headers = {"trakt-api-key": key, "trakt-api-version": "2", "Content-Type": "application/json"}
    rows = []
    for kind, field in (("movies", "movie"), ("shows", "show")):
        data = get_json(f"https://api.trakt.tv/{kind}/trending", headers=headers, params={"limit": c["size"]}) or []
        for i, r in enumerate(data, start=1):
            item = r[field]
            rows.append(_row("trakt", kind, i, item["title"], None, r.get("watchers"),
                             f"https://trakt.tv/{kind}/{item['ids']['slug']}"))
    return rows


def lastfm(c: dict) -> list[dict]:
    key = os.environ.get("LASTFM_API_KEY")
    if not key:
        log.warning("charts: LASTFM_API_KEY not set, skipping Last.fm")
        return []
    api = "https://ws.audioscrobbler.com/2.0/"
    base = {"api_key": key, "format": "json", "limit": c["size"]}
    tracks = (get_json(api, params={**base, "method": "geo.gettoptracks", "country": c["lastfm_country"]})
              or {}).get("tracks", {}).get("track", [])
    artists = (get_json(api, params={**base, "method": "chart.gettopartists"}) or {}).get("artists", {}).get("artist", [])
    return ([_row("lastfm", "tracks", i, t["name"], t["artist"]["name"], None, t.get("url"))
             for i, t in enumerate(tracks, start=1)]
            + [_row("lastfm", "artists", i, a["name"], None, None, a.get("url")) for i, a in enumerate(artists, start=1)])


COLLECTORS = [apple, anilist, openlibrary, google_trending, tmdb, trakt, lastfm]


def ingest() -> pd.DataFrame:
    c, rows = _cfg(), []
    for collect in COLLECTORS:  # each is best-effort, so one outage doesn't drop the rest
        try:
            got = collect(c)
            rows += got
            log.info("charts: %s %d rows", collect.__name__, len(got))
        except Exception as e:  # noqa: BLE001
            log.warning("charts: %s failed, skipping: %s", collect.__name__, e)
    now = datetime.now(UTC)
    df = pd.DataFrame(rows)
    return df[df["title"].notna()].assign(date=now.date(), fetched_at=now) if len(df) else df
