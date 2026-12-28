"""Meme formats that are still going strong on YouTube Shorts, whether or not they're growing today.

The leaderboard asks "is this growing?", one spelling and one category at a time. "in this town" failed both
ways: its Shorts were split between "in this town" / #inthistown and between two meme categories, so no single
count reached the bar, and it had taken off a month before YouTube collection began, so it looked flat. This check
counts every spelling in every meme category together, over two weeks, and asks "is this an established format?":

1. Said in titles   at least `min_title_share` of the channels using it say it in a title. Pasted tag blocks
                    ("funnyvideo finger") fail here: no title says them.
2. Named            creators also write it as one hashtag (#inthistown, #boomclap), at least `min_hashtag_channels`
                    of them. Phrases that just happen to be said in titles don't get a hashtag of their own.
3. Widely made      `min_channels` channels on `min_days` days, `min_recent_channels` of them in the last 3 days.
4. Watched          its median Short is at or above the `min_view_rank` percentile of the meme Shorts collected.
5. A meme           `min_meme_share` of all the channels using it on YouTube are in the meme categories
                    ("gta 6" is a game that memes mention).
6. Not our search   no blocklisted phrase, word we search YouTube for, or hashtag boilerplate (#viralvideo).

Phrases found in almost the same Shorts ("Boom Clap Trend | VICE CITY | GTA 6 GAMEPLAY") become one row, named
after the one titles open with. There is no age limit: a format stays listed for as long as it passes, so a
month-old one counts like a new one. Settings: `detection.still_popular`; evidence: experiments/runs/still_popular_2026_12.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import numpy as np
import pandas as pd

from ..features import SEGMENT, raw_tokens
from ..ingest.youtube import HASHTAG
from . import quality, scoring
from .shorts_terms import BOILERPLATE_PARTS, SAME_SHORTS

DEFAULTS = {
    "categories": ["memes_formats", "memes_internet"],
    "window_days": 14,
    "min_channels": 10,
    "min_days": 6,
    "min_recent_channels": 3,
    "min_title_share": 0.5,
    "min_hashtag_channels": 4,
    "min_view_rank": 0.45,
    "min_meme_share": 0.65,
}
COLS = ["term", "category", "channels", "days", "recent_channels", "title_share", "hashtag_channels", "view_rank",
        "median_views", "meme_share", "velocity", "first_seen", "also", "posts"]


def _key(text: str) -> str:
    """"In this town" and "#inthistown" -> "inthistown"."""
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _title_phrases(title: str) -> dict[str, tuple[str, int]]:
    """key -> (phrase, position) for the 2-4 word phrases of a title. Hashtags are cut out: they're counted apart."""
    out, at = {}, 0
    for seg in SEGMENT.split(HASHTAG.sub(" | ", title)):
        words = raw_tokens(seg)
        for n in (2, 3, 4):
            for i in range(len(words) - n + 1):
                phrase = " ".join(words[i:i + n])
                out.setdefault(_key(phrase), (phrase, at + i))
        at += len(words)
    return out


def _hashtag_keys(title: str, text: str) -> set[str]:
    """Keys of the Short's hashtags and one-word tags (`text` is "title | tags | hashtags | description")."""
    rest = text[len(title):] if text.startswith(title) else text
    tags = {_key(t) for t in rest.split(" | ") if t.strip() and " " not in t.strip()}
    return {k for k in tags | {_key(h) for h in HASHTAG.findall(text)} if k}


def _is_label(phrase: str, block, queries: set[str]) -> bool:
    """Blocklisted, a search of ours, or hashtag boilerplate: describes the video, doesn't name a format."""
    return (quality._covered(phrase, block) or quality._searched(phrase, queries)
            or bool(set(phrase.split()) & queries) or any(b in _key(phrase) for b in BOILERPLATE_PARTS))


def still_popular(posts: pd.DataFrame, as_of: date, cfg: dict | None = None, recent_days: int = 3) -> pd.DataFrame:
    """One row per established format, most channels first. `posts` = post_id, category, channel, date, title,
    text, score (views) of YouTube posts, any range; only the window up to as_of is read. Pure."""
    c = {**DEFAULTS, **(cfg or {})}
    window, memes = posts[(posts["date"] <= as_of) & (posts["date"] > as_of - timedelta(days=c["window_days"]))], set(c["categories"])
    if window.empty or not window["category"].isin(memes).any():
        return pd.DataFrame(columns=COLS)
    window = window.assign(meme=window["category"].isin(memes),
                           rank=window.groupby("category")["score"].rank(pct=True))
    # One row per video; a video found by several categories' searches counts as a meme if any of them is one.
    window = window.sort_values("meme", ascending=False).drop_duplicates("post_id")
    said, tagged = [], []
    for p in window.itertuples():
        said += [(k, phrase, at, p.post_id) for k, (phrase, at) in _title_phrases(p.title or "").items()]
        tagged += [(k, p.post_id) for k in _hashtag_keys(p.title or "", p.text or "")]
    said = pd.DataFrame(said, columns=["key", "phrase", "at", "post_id"])
    tagged = pd.DataFrame(tagged, columns=["key", "post_id"])
    said = said[said["key"].isin(set(tagged["key"]))]
    info = window[["post_id", "channel", "date", "meme", "rank", "score", "category"]]
    said, tagged = said.merge(info, on="post_id"), tagged[tagged["key"].isin(set(said["key"]))].merge(info, on="post_id")
    every = pd.concat([said, tagged]).drop_duplicates(["key", "post_id"])
    uses = every[every["meme"]]
    if uses.empty:
        return pd.DataFrame(columns=COLS)

    def channels(df):
        return df.groupby("key")["channel"].nunique()

    by = uses.groupby("key")
    g = pd.DataFrame({"channels": channels(uses), "days": by["date"].nunique(), "view_rank": by["rank"].median(),
                      "median_views": by["score"].median(), "first_seen": by["date"].min()})
    recent_start = as_of - timedelta(days=recent_days - 1)
    recent = uses[uses["date"] >= recent_start]
    g["recent_channels"] = channels(recent).reindex(g.index, fill_value=0)
    g["title_share"] = channels(said[said["meme"]]).reindex(g.index, fill_value=0) / g["channels"]
    g["hashtag_channels"] = channels(tagged).reindex(g.index, fill_value=0)
    g["meme_share"] = g["channels"] / channels(every)
    g = g[(g["channels"] >= c["min_channels"]) & (g["days"] >= c["min_days"])
          & (g["recent_channels"] >= c["min_recent_channels"]) & (g["title_share"] >= c["min_title_share"])
          & (g["hashtag_channels"] >= c["min_hashtag_channels"]) & (g["view_rank"] >= c["min_view_rank"])
          & (g["meme_share"] >= c["min_meme_share"])]
    said = said[said["key"].isin(g.index)]
    g["term"] = said.groupby("key")["phrase"].agg(lambda s: s.value_counts().index[0])
    g["at"] = said.groupby("key")["at"].mean()
    g["category"] = uses[uses["key"].isin(g.index)].groupby("key")["category"].agg(lambda s: s.value_counts().index[0])
    block, queries = quality.blocklist(), quality.query_terms()
    g = g[[not _is_label(t, block, queries) for t in g["term"]]]
    if g.empty:
        return pd.DataFrame(columns=COLS)
    g["posts"] = uses[uses["key"].isin(g.index)].groupby("key")["post_id"].agg(set)
    g["velocity"] = _velocity(g, window, recent_start)
    return _one_row_per_format(g)[COLS].reset_index(drop=True)


def _velocity(g: pd.DataFrame, window: pd.DataFrame, recent_start: date) -> pd.Series:
    """log2 of the format's share of meme channels now over its share earlier in the window (one channel added to both)."""
    memes = window[window["meme"]]
    is_now = memes["date"] >= recent_start
    now, before = memes[is_now], memes[~is_now]

    def share(posts: set, part: pd.DataFrame) -> float:
        return (part.loc[part["post_id"].isin(posts), "channel"].nunique() + 1) / max(part["channel"].nunique(), 1)
    return g["posts"].map(lambda p: float(np.log2(share(p, now) / share(p, before))) if len(before) else np.nan)


def _one_row_per_format(g: pd.DataFrame) -> pd.DataFrame:
    """Fold phrases found in almost the same Shorts into the one that titles open with; `also` lists the others."""
    groups: list[list[str]] = []
    g = g.sort_values(["channels", "title_share"], ascending=False)
    for key, posts in g["posts"].items():
        home = next((m for m in groups if len(posts & g.at[m[0], "posts"]) >= SAME_SHORTS * len(posts)), None)
        if home is None:
            groups.append([key])
        else:
            home.append(key)
    leads = {min(m, key=lambda k: (g.at[k, "at"], -g.at[k, "channels"])): m for m in groups}
    out = g.loc[list(leads)].copy()
    out["also"] = [[g.at[k, "term"] for k in m if k != lead] for lead, m in leads.items()]
    return out.sort_values("channels", ascending=False)


def add_to_board(board: pd.DataFrame, found: pd.DataFrame, min_score: float = 10.0,
                 min_channels: int = DEFAULTS["min_channels"]) -> pd.DataFrame:
    """Append formats that aren't already on the board as rising, flagged `still_popular`.

    They rank among the rising terms on how many channels make them: a format that only just qualifies (`min_channels`)
    scores `min_score`, the bar a rising term has to clear, and the score levels off at four times that.
    """
    board = board.assign(still_popular=False)
    have = {scoring.match_key(t) for t in board["term"]} if "term" in board else set()
    if "variants" in board:
        have |= {scoring.match_key(t) for vs in board["variants"] for t in vs}
    new = found[[scoring.match_key(t) not in have for t in found["term"]]] if len(found) else found
    if new.empty:
        return board
    score = (4 * min_score * new["channels"] / (new["channels"] + 3 * min_channels)).round(2)
    rows = pd.DataFrame({
        "term": new["term"], "category": new["category"], "best_score": score, "trend_score": score,
        "sources": [["youtube"]] * len(new), "top_source": "youtube", "velocity": new["velocity"].round(3),
        "recent_docs": new["recent_channels"].astype(float), "is_new": False, "cooling": False,
        "n_sources_agree": 0, "confirm_mult": 1.0, "confirmed_by": [[] for _ in range(len(new))],
        "variants": new["also"], "confidence": "medium",
        "confidence_notes": [[f"not rising, still popular: {r.channels} channels on {r.days} days, median "
                              f"{r.median_views:,.0f} views"] for r in new.itertuples()],
        "still_popular": True})
    return rows if board.empty else pd.concat([board, rows], ignore_index=True)
