"""Ranked "what's hot today" charts for media, apps and searches (free APIs).

  source            key                 chart(s)                                    value
  apple_music       none                Apple Music most played songs + albums     rank
  apple_podcasts    none                Apple Podcasts top shows                   rank
  apple_apps        none                App Store top free apps                    rank
  anilist           none                trending anime                             AniList trending score
  openlibrary       none                books trending today                       rank
  google_trending   none                Google "Trending now" searches (RSS)       approx. searches
                                        + Trending now by category (page data)     approx. searches
  tmdb              TMDB_API_KEY        trending movies + TV today                 TMDB popularity
  trakt             TRAKT_CLIENT_ID     trending movies + shows                    people watching now
  lastfm            LASTFM_API_KEY      top tracks (country) + top artists         rank
  bluesky_trending  none                Bluesky trending topics (by topic category) posts in the topic
  mastodon_links    none                news links shared most on Mastodon         accounts sharing it (~2 days)
  polymarket        none                prediction markets by 24h volume, per tag  USD traded in 24h
  nyt               NYT_API_KEY         New York Times most viewed articles (1d)   rank

Rank-only charts store value = None; dbt turns rank into a score (climbing = rising).
None of these can look back in time, so each source warms up for 10 daily runs.
"""
from __future__ import annotations

import json
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import pandas as pd

from ..config import load_config
from .http import fetch, get_json

log = logging.getLogger(__name__)
MEDIA = "media_entertainment"


SOCIETY = "society"
KEYS = {"tmdb": "TMDB_API_KEY", "trakt": "TRAKT_CLIENT_ID", "lastfm": "LASTFM_API_KEY",
        "nyt": "NYT_API_KEY"}  # collector -> env var
# Bluesky topic category -> our category (overridable with charts.bluesky_categories); unlisted ones are skipped.
BLUESKY_CATEGORIES = {"politics": SOCIETY, "business": SOCIETY, "culture": SOCIETY, "entertainment": MEDIA,
                      "video-games": "games", "science-tech": "tech_news"}
# Polymarket tag slug -> our category (overridable with charts.polymarket_tags).
POLYMARKET_TAGS = {"politics": SOCIETY, "pop-culture": SOCIETY}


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
    data = get_json("https://graphql.anilist.co", method="POST", json={"query": query, "variables": {"n": min(c["size"], 50)}})
    media = ((data or {}).get("data") or {}).get("Page", {}).get("media", [])
    return [_row("anilist", "anime", i, m["title"]["english"] or m["title"]["romaji"], None, m.get("trending"),
                 m.get("siteUrl"), (m.get("coverImage") or {}).get("medium")) for i, m in enumerate(media, start=1)]


def openlibrary(c: dict) -> list[dict]:
    works = (get_json("https://openlibrary.org/trending/daily.json", params={"limit": c["size"]}) or {}).get("works", [])
    return [_row("openlibrary", "books", i, w["title"], ", ".join(w.get("author_name", [])[:2]) or None, None,
                 f"https://openlibrary.org{w['key']}",
                 f"https://covers.openlibrary.org/b/id/{w['cover_i']}-M.jpg" if w.get("cover_i") else None)
            for i, w in enumerate(works, start=1)]


def google_trending(c: dict) -> list[dict]:
    resp = fetch("https://trends.google.com/trending/rss", params={"geo": c["country"].upper()})
    if resp is None:
        return []
    ns = {"ht": "https://trends.google.com/trending/rss"}
    rows = []
    for i, item in enumerate(ET.fromstring(resp.content).iter("item"), start=1):
        traffic = (item.findtext("ht:approx_traffic", "", ns) or "").replace(",", "").rstrip("+")
        rows.append(_row("google_trending", "searches", i, item.findtext("title"), None,
                         float(traffic) if traffic.isdigit() else None, None,
                         item.findtext("ht:picture", None, ns), "search_trends"))
    return rows


def google_trending_categories(c: dict) -> list[dict]:
    """Trending now (past 24h) for the category ids in config charts.google_categories.

    The RSS feed ignores `category`, so this reads the list the /trending page ships inline
    (AF_initDataCallback ds:0): each trend is [title, _, geo, start, end, _, volume, _, pct, related, cat_ids, ...].
    """
    cats = {int(k): v for k, v in (c.get("google_categories") or {}).items()}
    if not cats:
        return []
    resp = fetch("https://trends.google.com/trending", params={"geo": c["country"].upper(), "hours": 24, "hl": "en-US"})
    if resp is None:
        return []
    m = re.search(r"key: 'ds:0'.*?data:(\[.*?\]), sideChannel:", resp.text, re.S)
    if not m:  # raise so ingest logs it as a failure instead of a quiet 0 rows
        raise ValueError("Trending now page layout changed (no ds:0 data)")
    trends = sorted(json.loads(m.group(1))[1], key=lambda t: -(t[6] or 0))
    rows, ranks = [], {}
    for t in trends:
        for cat in dict.fromkeys(cats[i] for i in (t[10] or []) if i in cats):
            if (rank := ranks.get(cat, 0) + 1) <= c["size"]:
                ranks[cat] = rank
                rows.append(_row("google_trending", "searches_by_category", rank, t[0], None,
                                 float(t[6]) if t[6] else None, category=cat))
    return rows


def tmdb(c: dict) -> list[dict]:
    key = os.environ["TMDB_API_KEY"]
    rows = []
    for kind in ("movie", "tv"):
        data = get_json(f"https://api.themoviedb.org/3/trending/{kind}/day", params={"api_key": key}) or {}
        for i, r in enumerate(data.get("results", [])[: c["size"]], start=1):
            rows.append(_row("tmdb", kind, i, r.get("title") or r.get("name"), None, r.get("popularity"),
                             f"https://www.themoviedb.org/{kind}/{r['id']}",
                             f"https://image.tmdb.org/t/p/w185{r['poster_path']}" if r.get("poster_path") else None))
    return rows


def trakt(c: dict) -> list[dict]:
    key = os.environ["TRAKT_CLIENT_ID"]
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
    key = os.environ["LASTFM_API_KEY"]
    api = "https://ws.audioscrobbler.com/2.0/"
    base = {"api_key": key, "format": "json", "limit": c["size"]}
    tracks = (get_json(api, params={**base, "method": "geo.gettoptracks", "country": c["lastfm_country"]})
              or {}).get("tracks", {}).get("track", [])
    artists = (get_json(api, params={**base, "method": "chart.gettopartists"}) or {}).get("artists", {}).get("artist", [])
    return ([_row("lastfm", "tracks", i, t["name"], t["artist"]["name"], None, t.get("url"))
             for i, t in enumerate(tracks, start=1)]
            + [_row("lastfm", "artists", i, a["name"], None, None, a.get("url")) for i, a in enumerate(artists, start=1)])


def bluesky_trending(c: dict) -> list[dict]:
    """Bluesky's trending topics (the "Trending" list in the app), public AppView, no login.

    Each topic is a short title ("Dune: Part Three hits theaters") with a category, a status
    (hot, saturating, cooling, stale) and how many posts are in it. Undocumented ("unspecced") endpoint.
    """
    cats = {**BLUESKY_CATEGORIES, **(c.get("bluesky_categories") or {})}
    data = get_json("https://public.api.bsky.app/xrpc/app.bsky.unspecced.getTrends", params={"limit": 25}) or {}
    rows, ranks = [], {}
    for t in data.get("trends", []):
        if not (cat := cats.get(t.get("category") or "")) or not t.get("displayName"):
            continue
        ranks[cat] = rank = ranks.get(cat, 0) + 1
        link = t.get("link") or ""
        rows.append(_row("bluesky_trending", t.get("category"), rank, t["displayName"], None,
                         float(t["postCount"]) if t.get("postCount") else None,
                         f"https://bsky.app{link}" if link.startswith("/") else link or None, category=cat))
    return rows


def mastodon_links(c: dict) -> list[dict]:
    """News links shared most on Mastodon (public /api/v1/trends/links, no key, 20 per page).

    value = distinct accounts that shared the link today plus yesterday (history[0] is today so far).
    """
    rows = []
    for instance in c.get("mastodon_instances") or ["mastodon.social"]:
        links = []
        for offset in (0, 20):
            page = get_json(f"https://{instance}/api/v1/trends/links", params={"limit": 20, "offset": offset})
            if not isinstance(page, list):
                break
            links += page
            if len(page) < 20:
                break
        for i, link in enumerate(links[: c["size"]], start=1):
            hist = link.get("history") or []
            accounts = sum(int(h.get("accounts") or 0) for h in hist[:2])
            rows.append(_row("mastodon_links", instance, i, (link.get("title") or "").strip(),
                             link.get("provider_name") or None, float(accounts) if accounts else None,
                             link.get("url"), link.get("image"), SOCIETY))
    return rows


def polymarket(c: dict) -> list[dict]:
    """Open Polymarket events with the most money traded in the last 24h, per tag (public Gamma API, no key).

    What people are betting on is a read on which political and pop-culture stories have attention.
    """
    tags = {**POLYMARKET_TAGS, **(c.get("polymarket_tags") or {})}
    rows = []
    for tag, cat in tags.items():
        if not cat:
            continue
        params = {"tag_slug": tag, "closed": "false", "order": "volume24hr", "ascending": "false",
                  "limit": min(c["size"], 50)}
        events = get_json("https://gamma-api.polymarket.com/events", params=params)
        for i, e in enumerate(events if isinstance(events, list) else [], start=1):
            vol = e.get("volume24hr")
            rows.append(_row("polymarket", tag, i, e.get("title"), None, float(vol) if vol else None,
                             f"https://polymarket.com/event/{e['slug']}" if e.get("slug") else None,
                             e.get("icon") or e.get("image"), cat))
    return rows


def nyt(c: dict) -> list[dict]:
    """New York Times most viewed articles over the last day (Most Popular API, free key)."""
    data = get_json("https://api.nytimes.com/svc/mostpopular/v2/viewed/1.json",
                    params={"api-key": os.environ["NYT_API_KEY"]}) or {}
    rows = []
    for i, r in enumerate(data.get("results", [])[: c["size"]], start=1):
        meta = [m for media in r.get("media") or [] for m in media.get("media-metadata") or []]
        rows.append(_row("nyt", r.get("section") or "viewed", i, r.get("title"), r.get("section"), None,
                         r.get("url"), meta[0]["url"] if meta else None, SOCIETY))
    return rows


COLLECTORS = [apple, anilist, openlibrary, google_trending, google_trending_categories, tmdb, trakt, lastfm,
              bluesky_trending, mastodon_links, polymarket, nyt]


def ingest() -> pd.DataFrame:
    c, rows = load_config()["charts"], []
    for collect in COLLECTORS:  # each is best-effort, so one outage doesn't drop the rest
        if (env := KEYS.get(collect.__name__)) and not os.environ.get(env):
            log.warning("charts: %s not set, skipping %s", env, collect.__name__)
            continue
        try:
            got = collect(c)
            rows += got
            log.info("charts: %s %d rows", collect.__name__, len(got))
        except Exception as e:  # noqa: BLE001
            log.warning("charts: %s failed, skipping: %s", collect.__name__, e)
    now = datetime.now(UTC)
    return pd.DataFrame(rows).assign(date=now.date(), fetched_at=now) if rows else pd.DataFrame()
