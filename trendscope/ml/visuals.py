"""Pictures and one-line context for the dashboard's "at a glance" cards.

Runs in the daily pipeline (Dagster asset `term_visuals`) so the dashboard never calls an
API while someone is looking at it. Everything here is free and keyless:

  * games       Steam header art and Twitch box art, built from ids we already collect
  * YouTube     the thumbnail of the most-viewed Short that mentions the term
  * everything  the matching Wikipedia article's lead image and short description
                (MediaWiki action API, cached for CACHE_DAYS so each term is looked up rarely)

Output: data/marts/term_visuals.parquet, one row per lower-cased term.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import pandas as pd

from .. import storage
from ..ingest.http import get_json

log = logging.getLogger(__name__)

WIKI_API = "https://en.wikipedia.org/w/api.php"
STEAM_HEADER = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg"
STEAM_STORE = "https://store.steampowered.com/app/{appid}/"
TWITCH_BOXART = "https://static-cdn.jtvnw.net/ttv-boxart/{game_id}-285x380.jpg"
TWITCH_SEARCH = "https://www.twitch.tv/search?term={q}"
YT_THUMB = "https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
CACHE_DAYS = 14        # re-check a term's Wikipedia match this often
MAX_LOOKUPS = 80       # Wikipedia calls per run; the rest wait for tomorrow
COLUMNS = ["key", "term", "image_url", "image_source", "description", "link",
           "wiki_title", "wiki_description", "wiki_image", "wiki_url", "wiki_checked_at"]


def norm_key(term: str) -> str:
    return " ".join(str(term).lower().split())


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", text)


def youtube_video_id(url: str | None) -> str | None:
    m = re.search(r"(?:shorts/|v=|youtu\.be/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else None


def youtube_thumb(video_id: str | None) -> str | None:
    return YT_THUMB.format(video_id=video_id) if video_id else None


def pick_wiki_page(term: str, pages: list[dict]) -> dict | None:
    """Choose a search hit only when it clearly names the same thing.

    Search hits must not be disambiguation pages or "Title (qualifier)" pages, and every word
    of the title has to appear in the term ("Pop Mart" for "crybaby pop mart" is fine,
    "Astra (rocket)" for a news term "astra" is not). A wrong picture is worse than none.
    """
    pages = sorted((p for p in pages if not p.get("missing") and not p.get("invalid")),
                   key=lambda p: p.get("index", 0))
    for p in pages[:3]:
        if "disambiguation" in (p.get("pageprops") or {}):
            continue
        title = p.get("title", "")
        if "(" in title:
            continue
        tt, term_tokens = set(_tokens(title)), set(_tokens(term))
        if tt and tt <= term_tokens:
            return p
    return None


def wiki_lookup(term: str) -> dict | None:
    """Lead image + short description of the Wikipedia article for `term`, or None."""
    params = {"action": "query", "format": "json", "formatversion": 2, "redirects": 1,
              "prop": "pageimages|description|pageprops", "piprop": "thumbnail", "pithumbsize": 480,
              "ppprop": "disambiguation", "generator": "search", "gsrsearch": term, "gsrlimit": 3,
              "gsrnamespace": 0}
    data = get_json(WIKI_API, params=params, pause=0.2) or {}
    page = pick_wiki_page(term, data.get("query", {}).get("pages", []))
    if page is None:
        return None
    title = page["title"]
    return {"title": title, "description": page.get("description"),
            "image": (page.get("thumbnail") or {}).get("source"),
            "url": "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"))}


def _fresh(checked_at, now: datetime) -> bool:
    if checked_at is None or pd.isna(checked_at):
        return False
    return now - pd.Timestamp(checked_at).to_pydatetime() < timedelta(days=CACHE_DAYS)


def build_visuals(items: pd.DataFrame, *, posts: pd.DataFrame | None = None,
                  steam_ids: dict[str, int] | None = None, twitch_ids: dict[str, str] | None = None,
                  previous: pd.DataFrame | None = None, lookup=wiki_lookup,
                  now: datetime | None = None, max_lookups: int = MAX_LOOKUPS) -> pd.DataFrame:
    """One row per term with the best free image and a short description.

    items: columns term and game (True when the term is a game, so "rust" the language never
           gets the game's art; games with Steam/Twitch art skip the Wikipedia lookup).
    posts: sample posts (term, source, url, score), used for YouTube thumbnails.
    previous: last run's output; Wikipedia results younger than CACHE_DAYS are reused.
    """
    now = now or datetime.now(UTC)
    steam_ids, twitch_ids = steam_ids or {}, twitch_ids or {}
    cache = {}
    if previous is not None and not previous.empty:
        cache = {r["key"]: r for r in previous.to_dict("records") if _fresh(r.get("wiki_checked_at"), now)}
    yt = {}
    if posts is not None and not posts.empty:
        vids = posts[posts["source"] == "youtube"].sort_values("score", ascending=False)
        for r in vids.itertuples():
            yt.setdefault(norm_key(r.term), youtube_video_id(r.url))

    rows, lookups, seen = [], 0, set()
    for item in items.itertuples():
        key = norm_key(item.term)
        if key in seen:
            continue
        seen.add(key)
        image, source, link = None, None, None
        if item.game and key in steam_ids:
            image, source = STEAM_HEADER.format(appid=steam_ids[key]), "steam"
            link = STEAM_STORE.format(appid=steam_ids[key])
        elif item.game and key in twitch_ids:
            image, source = TWITCH_BOXART.format(game_id=twitch_ids[key]), "twitch"
            link = TWITCH_SEARCH.format(q=quote(str(item.term)))

        wiki, checked = None, None  # games with art skip Wikipedia: their art is better
        if image:
            pass
        elif key in cache:
            c = cache[key]
            wiki = {"title": c.get("wiki_title"), "description": c.get("wiki_description"),
                    "image": c.get("wiki_image"), "url": c.get("wiki_url")} if c.get("wiki_title") else None
            checked = c.get("wiki_checked_at")
        elif lookups < max_lookups:  # over budget: checked stays None, so the next run tries again
            lookups += 1
            try:
                wiki = lookup(str(item.term))
            except Exception as e:  # noqa: BLE001  pictures are nice-to-have, never fail the run
                log.warning("wikipedia lookup failed for %r: %s", item.term, e)
            checked = now

        if image is None and wiki and wiki.get("image"):
            image, source = wiki["image"], "wikipedia"
        if image is None and yt.get(key):
            image, source = youtube_thumb(yt[key]), "youtube"
        rows.append({
            "key": key, "term": str(item.term), "image_url": image, "image_source": source,
            "description": (wiki or {}).get("description"), "link": link or (wiki or {}).get("url"),
            "wiki_title": (wiki or {}).get("title"), "wiki_description": (wiki or {}).get("description"),
            "wiki_image": (wiki or {}).get("image"), "wiki_url": (wiki or {}).get("url"),
            "wiki_checked_at": checked,
        })
    log.info("visuals: %d terms, %d with images, %d Wikipedia lookups",
             len(rows), sum(r["image_url"] is not None for r in rows), lookups)
    out = pd.DataFrame(rows, columns=COLUMNS)
    out["wiki_checked_at"] = pd.to_datetime(out["wiki_checked_at"], utc=True)
    return out


def _mart(name: str) -> pd.DataFrame:
    p = storage.MARTS_DIR / f"{name}.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


def term_visuals(read_sql) -> pd.DataFrame:
    """Build and export term_visuals for everything the dashboard shows as a card."""
    board, games, movers = _mart("leaderboard"), _mart("games_now"), _mart("games_movers")
    frames = []
    if not board.empty:
        frames.append(pd.DataFrame({"term": board["term"], "game": board["category"] == "games"}))
    if not games.empty:
        frames.append(pd.DataFrame({"term": games["game"].head(12), "game": True}))
    if not movers.empty:
        frames.append(pd.DataFrame({"term": movers["term"].head(12), "game": True}))
    items = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["term", "game"])

    steam_ids, twitch_ids = {}, {}
    try:
        df = read_sql("""select game, appid from stg_steam_players
                         union all select game, appid from stg_steam_featured""")
        steam_ids = {norm_key(g): int(a) for g, a in zip(df["game"], df["appid"], strict=False)}
        df = read_sql("select game, game_id from stg_twitch_games")
        twitch_ids = {norm_key(g): str(i) for g, i in zip(df["game"], df["game_id"], strict=False)}
    except Exception as e:  # noqa: BLE001
        log.warning("visuals: no game ids (%s)", e)

    out = build_visuals(items, posts=_mart("sample_posts"), steam_ids=steam_ids, twitch_ids=twitch_ids,
                        previous=_mart("term_visuals"))
    storage.write_mart("term_visuals", out)
    return out
