"""Generate SYNTHETIC data so you can try the pipeline and dashboard offline.

  TRENDSCOPE_ROOT=/tmp/demo python scripts/seed_demo.py
  (cd dbt && TRENDSCOPE_DATA=/tmp/demo/data dbt parse --quiet)
  TRENDSCOPE_ROOT=/tmp/demo dagster job execute -m trendscope.definitions -j transform_and_score
  TRENDSCOPE_ROOT=/tmp/demo streamlit run app/streamlit_app.py

Never point this at the real data/ folder: it writes fake posts.
"""
from __future__ import annotations

import os
import random
import shutil
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pandas as pd

root = Path(os.environ.get("TRENDSCOPE_ROOT", ""))
if not os.environ.get("TRENDSCOPE_ROOT") or (root / "data").resolve() == (Path(__file__).parents[1] / "data").resolve():
    sys.exit("Set TRENDSCOPE_ROOT to a scratch folder (not this repo) before seeding demo data.")
(root / "config").mkdir(parents=True, exist_ok=True)
shutil.copy(Path(__file__).parents[1] / "config" / "sources.yaml", root / "config" / "sources.yaml")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trendscope import storage  # noqa: E402  (import after TRENDSCOPE_ROOT is set)

storage.ensure_schemas()
random.seed(7)
today = date.today()
DAYS = 45
background = {
    "collectibles_toys": ["figure", "collection", "haul", "plush", "display shelf", "rare pull", "series"],
    "tech_gadgets": ["keyboard", "keycaps", "lubed switches", "budget build", "iem", "desk setup"],
    "memes_internet": ["template", "reaction", "cursed", "wholesome", "repost", "trend explained"],
    "food_desserts": ["sourdough", "cookies", "cheesecake", "brownies", "croissant", "snack haul"],
    "memes_formats": ["obby", "lobby", "npc", "sigma", "skit", "roleplay"],
}
# term -> (category, day it starts emerging, daily growth multiplier)
emerging = {
    "labubu": ("collectibles_toys", 6, 1.6),
    "magnetic switches": ("tech_gadgets", 4, 1.7),
    "dubai chocolate": ("food_desserts", 8, 1.4),
    "italian brainrot": ("memes_internet", 3, 2.0),
    "in this town": ("memes_formats", 7, 1.6),   # a phrase made of stopwords, caught by phrase mode
}

SUFFIX = ["this week", "finally arrived", "worth it?", "first try", "hot take", "from Target", "restock"]
rows, pid = [], 0
for d in range(DAYS):
    day = today - timedelta(days=DAYS - d)
    for cat, words in background.items():
        n = random.randint(80, 120)
        for _ in range(n):
            pid += 1
            rows.append((pid, cat, day, f"My {random.choice(words)} {random.choice(words)} {random.choice(SUFFIX)}"))
        for term, (tcat, start, growth) in emerging.items():
            if tcat != cat:
                continue
            days_in = d - (DAYS - start)
            k = int(1 + 2 * growth ** days_in) if days_in >= 0 else random.randint(0, 1)
            for _ in range(k):
                pid += 1
                rows.append((pid, cat, day, f"{term} {random.choice(words)} {random.choice(SUFFIX)}"))

SOURCES = ["reddit", "bluesky", "youtube"]
PREFIX = {"reddit": "demo_", "bluesky": "bsky_demo_", "youtube": "yt_demo"}
posts = pd.DataFrame([{
    "id": PREFIX[src] + str(i), "source": src, "category": c, "channel": c,
    "created_at": datetime.combine(dy, time(12), tzinfo=UTC),
    "title": t, "body": "",
    "score": random.randint(1_000, 2_000_000) if src == "youtube" else random.randint(1, 500),
    "num_comments": 3, "url": "",
} for i, c, dy, t in rows for src in [random.choice(SOURCES)]])
for src, dataset in [("reddit", "reddit_posts"), ("bluesky", "bsky_posts"), ("youtube", "youtube_posts")]:
    storage.write_raw(dataset, posts[posts["source"] == src], today)

yt = posts[posts["source"] == "youtube"]
stats = pd.DataFrame({
    "video_id": yt["id"].str.removeprefix("yt_"),
    "fetched_at": pd.Timestamp.now(tz="UTC"),
    "views": yt["score"], "likes": (yt["score"] * 0.05).astype(int), "comments": 10,
})
storage.write_raw("yt_video_stats", stats, today)

wiki = []
for d in range(DAYS):
    day = today - timedelta(days=DAYS - d)
    wiki.append({"date": day, "source": "wikipedia", "category": "collectibles_toys", "term": "labubu",
                 "value": 2000 + (d > DAYS - 6) * 1500 * (d - DAYS + 7) + random.randint(-150, 150)})
    wiki.append({"date": day, "source": "wikipedia", "category": "food_desserts", "term": "matcha",
                 "value": 3000 + random.randint(-200, 200)})
storage.write_raw("wiki_pageviews", pd.DataFrame(wiki), today)

# GDELT news: Dubai chocolate coverage picking up over the last few days.
news = [{"date": today - timedelta(days=DAYS - d), "source": "gdelt", "category": "food_desserts",
         "term": "dubai chocolate", "value": 20 + (d > DAYS - 4) * 25 * (d - DAYS + 5) + random.randint(-4, 4),
         "total": 150_000, "fetched_at": pd.Timestamp.now(tz="UTC")} for d in range(DAYS)]
storage.write_raw("gdelt_news", pd.DataFrame(news), today)

# Games: one game breaking out on Steam and Twitch, the rest steady.
steam_rows, twitch_rows = [], []
for d in range(DAYS):
    day = today - timedelta(days=DAYS - d)
    ts = datetime.combine(day, time(13), tzinfo=UTC)
    for appid, name, base in [(1, "Steady Shooter", 500_000), (2, "Cozy Farm Sim", 40_000), (3, "Breakout Roguelike", 3_000)]:
        players = base * (1 + 0.6 * max(0, d - (DAYS - 5))) if appid == 3 else base
        players = int(players * random.uniform(0.95, 1.05))
        steam_rows.append({"date": day, "fetched_at": ts, "appid": appid, "name": name,
                           "players": players, "peak_players": int(players * 1.3), "rank": appid})
        twitch_rows.append({"date": day, "fetched_at": ts, "game_id": str(appid), "name": name,
                            "viewers": players // 20, "live_channels": 100, "rank": appid})
storage.write_raw("steam_players", pd.DataFrame(steam_rows), today)
storage.write_raw("twitch_games", pd.DataFrame(twitch_rows), today)
# Meme sources: a template climbing Imgflip, a hashtag taking off on Mastodon, a Roblox breakout.
img_rows, tag_rows, rbx_rows = [], [], []
for d in range(DAYS):
    day = today - timedelta(days=DAYS - d)
    ts = datetime.combine(day, time(13), tzinfo=UTC)
    climber = max(2, 60 - 8 * max(0, d - (DAYS - 7)))
    for i, name in enumerate(["Drake Hotline Bling", "Distracted Boyfriend", "Two Buttons"], start=1):
        img_rows.append({"date": day, "fetched_at": ts, "template_id": str(i), "name": name, "rank": i + 1,
                         "captions": 1_000_000 + d * 1000, "url": ""})
    img_rows.append({"date": day, "fetched_at": ts, "template_id": "99", "name": "Demo Rising Template",
                     "rank": climber, "captions": 5000 + d * 400, "url": ""})
    for tag, base, boom in [("caturday", 300, False), ("photography", 500, False), ("demoformat", 4, True)]:
        acc = base * (1 + 0.8 * max(0, d - (DAYS - 5))) if boom else base
        acc = int(acc * random.uniform(0.9, 1.1))
        tag_rows.append({"date": day, "fetched_at": ts, "instance": "mastodon.social", "tag": tag,
                         "uses": acc * 2, "accounts": acc})
    for uid, name, base in [(1, "Steady Obby", 80_000), (2, "Demo Brainrot Tycoon", 5_000)]:
        players = base * (1 + 0.7 * max(0, d - (DAYS - 5))) if uid == 2 else base
        rbx_rows.append({"date": day, "fetched_at": ts, "universe_id": uid, "name": name,
                         "players": int(players * random.uniform(0.95, 1.05)), "chart": "top-playing-now",
                         "rank": uid})
storage.write_raw("imgflip_templates", pd.DataFrame(img_rows), today)
storage.write_raw("mastodon_tags", pd.DataFrame(tag_rows), today)
storage.write_raw("roblox_games", pd.DataFrame(rbx_rows), today)

# Media charts: one show climbing TMDB, one steady song on Apple Music (rank only), one Polymarket market.
chart_rows = []
for d in range(DAYS):
    day = today - timedelta(days=DAYS - d)
    ts = datetime.combine(day, time(13), tzinfo=UTC)
    chart_rows.append({"date": day, "fetched_at": ts, "source": "tmdb", "chart": "tv", "category": "media_entertainment",
                       "rank": 5, "title": "Breakout Drama", "value": 50 * (1 + 0.8 * max(0, d - (DAYS - 5)))})
    chart_rows.append({"date": day, "fetched_at": ts, "source": "apple_music", "chart": "songs",
                       "category": "media_entertainment", "rank": 3, "title": "Steady Song", "creator": "Band"})
    # A prediction market drawing more money each day (society category).
    chart_rows.append({"date": day, "fetched_at": ts, "source": "polymarket", "chart": "politics", "category": "society",
                       "rank": 2, "title": "Will the bill pass?", "value": 1e5 * (1 + 0.5 * max(0, d - (DAYS - 5)))})
storage.write_raw("charts", pd.DataFrame(chart_rows), today)
print(f"seeded {len(posts)} synthetic posts (Reddit, Bluesky, YouTube) and {len(wiki)} pageview rows into {root / 'data'}")
