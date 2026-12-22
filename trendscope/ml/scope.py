"""Trend scope: is a topic Roblox-native, a broader trend Roblox adopted, or cross-platform?

Runs after the leaderboard and never changes it. For each candidate topic it separates

  the underlying topic       "brainrot", "attack on titan", a leaderboard term
  Roblox manifestations      games whose title uses it ("Steal a Brainrot"), and title formats ("steal a ...")
  external manifestations    posts, searches, pageviews and charts on other platforms that use the same name

and labels it (see `classify`):

  cross_platform                   independent activity on 2+ external platform families
  broader_trend_adopted_by_roblox  the same, plus Roblox games using it (Roblox adopts or amplifies it)
  roblox_native                    Roblox games only: formats, genres, copycats, platform culture
  emerging_unconfirmed             early or single-platform signals
  uncertain                        too little or conflicting evidence

External evidence must be independent: posts that mention Roblox (or a tracked Roblox game) are Roblox content
travelling to YouTube or Bluesky, not interest outside Roblox, so they're counted apart. Accounts count once and
copy-pasted texts count once. A topic whose name is an everyday word ("egg", "dress to impress") can't be
confirmed by posts at all, because a match on the word says nothing about the meaning.

Three scores, each 0-100 and built from named components (stored next to it):

  roblox_momentum    player growth, independent adopters, new games, player scale (Roblox only)
  cultural_momentum  independent external platforms, their growth, accounts, encyclopedic/media presence
                     (Roblox never counts, so many Roblox game titles can't inflate it)
  roblox_adoption    how strongly Roblox is taking up a topic that already has independent external evidence

All thresholds are in config/sources.yaml `scope:`; docs/trend-scope.md explains the rules and their limits.
"""
from __future__ import annotations

import argparse
import logging
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from difflib import SequenceMatcher

import duckdb
import numpy as np
import pandas as pd

from ..config import load_config
from ..features import STOP
from .quality import zipf
from .scoring import family, match_key, normalize_term

log = logging.getLogger(__name__)

SCOPES = ("cross_platform", "broader_trend_adopted_by_roblox", "roblox_native", "emerging_unconfirmed", "uncertain")
DEFAULTS = {
    "window_days": 28, "recent_days": 3,
    "game_min_players": 1000, "native_min_independent": 2, "native_min_players": 5000,
    "copycat_similarity": 0.85, "new_game_days": 60,
    "min_independent_authors": 3, "cross_min_families": 2,
    "single_word_max_zipf": 2.5, "phrase_common_zipf": 3.5, "meaning_top_terms": 40, "meaning_min_overlap": 0.15,
    "order_min_days": 7, "title_context": True,
    "roblox_markers": ["roblox", "rblx", "robux"],
    "format_verbs": ["steal", "grow", "build", "raise", "be", "become", "feed"],
    "format_suffixes": ["simulator", "tycoon", "rng", "obby", "tower defense", "rp"],
    "genre_words": ["simulator", "tycoon", "obby", "rp", "rng", "anime", "ragdoll", "horror"],
    "max_topics": 400,
}
ARTICLES = {"a": "a", "an": "a", "the": "the", "your": "your", "for": "for"}
COUNT_WORDS = {"days", "nights", "players", "player", "miles", "stages", "levels", "floors", "seconds", "minutes"}
POST_SOURCES = {"bluesky", "youtube", "hackernews", "reddit"}
# Encyclopedic, news and media lists: a name there is established outside any one social platform.
# (Google search interest is evidence too, but of demand, not of an established name.)
KNOWLEDGE_FAMILIES = {"wikipedia", "gdelt", "tmdb", "trakt", "anilist", "openlibrary", "lastfm",
                      "apple_music", "apple_podcasts", "nyt"}
# Score weights (components are each 0-1). Documented in docs/trend-scope.md.
ROBLOX_W = {"growth": 0.35, "breadth": 0.30, "novelty": 0.15, "scale": 0.20}
CULTURE_W = {"breadth": 0.40, "growth": 0.30, "volume": 0.20, "knowledge": 0.10}
ADOPT_W = {"breadth": 0.50, "growth": 0.30, "recency": 0.20}


def settings(cfg: dict | None = None) -> dict:
    return {**DEFAULTS, **(load_config().get("scope", {}) if cfg is None else cfg)}


# ---------- text ----------

_POSSESSIVE = re.compile(r"['’]s\b")
EXTRA_STOP = {"dont", "cant", "wont", "im", "ive", "its", "lets", "vs", "ft", "feat", "ep", "upd", "pt"}


def norm(text: str) -> str:
    """Words of a title or post, lowercased, with tags, emoji and punctuation removed (#tags become words).

    "Dandy's World" -> "dandy world", "DON'T TRUST" -> "dont trust".
    """
    t = re.sub(r"['’]", "", _POSSESSIVE.sub("", str(text or "")))
    return " ".join(normalize_term(t).replace("#", " ").split())


def _content(words: list[str], s: dict) -> list[str]:
    genre = set(s["genre_words"]) | EXTRA_STOP
    return [w for w in words if w not in STOP and w not in genre and any(c.isalpha() for c in w) and len(w) > 1]


def is_ambiguous(topic: str, s: dict, named: bool = False) -> bool:
    """True when the name alone can't tell which meaning a post has: an everyday word or all-everyday phrase.

    "brainrot" (Zipf 0) and "squid game" (squid 3.4) are specific; "egg" (4.5), "dandy" (3.3), "dress to impress"
    and "murder mystery" (every word common) are not. named: a multi-word topic that is the name of an
    encyclopedia article or chart entry ("attack on titan" on AniList) is a name, not everyday words.
    """
    words = _content(topic.split(), s)
    if not words:
        return True
    if named and " " in topic:
        return False
    if len(topic.split()) == 1:
        return zipf(topic) >= s["single_word_max_zipf"]
    return min(zipf(w) for w in words) >= s["phrase_common_zipf"]


@dataclass
class Title:
    title: str                     # normalized full title
    format: str | None = None      # "steal a ...", "... rp", "N days ...", "+1 ...", "... but ..."
    subject: str = ""              # what the format is applied to ("brainrot")
    ngrams: set[str] = field(default_factory=set)


def parse_title(name: str, s: dict) -> Title:
    """Split a Roblox game title into its format and subject, plus topic n-grams.

    "[🎄] Steal a Brainrot" -> format "steal a ...", subject "brainrot"; "Brookhaven 🏡RP" -> "... rp" / "brookhaven";
    "99 Nights in the Forest" -> "N nights ..." / "forest"; "obby but you shrink" -> "... but ..." / "obby".
    """
    t = norm(name)
    w = t.split()
    fmt, subject = None, w
    suffixes = sorted(s["format_suffixes"], key=lambda x: -len(x.split()))
    if len(w) >= 3 and w[0] in s["format_verbs"] and w[1] in ARTICLES:
        fmt, subject = f"{w[0]} {ARTICLES[w[1]]} ...", w[2:]
    elif len(w) >= 3 and w[0].lstrip("+").isdigit() and w[1] in COUNT_WORDS:
        fmt, subject = ("+1 ..." if w[0] == "+1" else f"N {w[1]} ..."), w[2:]
    elif len(w) >= 2 and w[0] == "+1":
        fmt, subject = "+1 ...", w[1:]
    elif "but" in w[1:-1]:
        i = w.index("but", 1)
        fmt, subject = "... but ...", w[:i]
    else:
        for suf in suffixes:
            n = len(suf.split())
            if len(w) > n and " ".join(w[-n:]) == suf:
                fmt, subject = f"... {suf}", w[:-n]
                break
    return Title(t, fmt, " ".join(subject), topic_ngrams(t, s))


def topic_ngrams(title: str, s: dict, max_n: int = 4) -> set[str]:
    """Contiguous 1-4 word phrases that could name a topic: they start on a content word and end on one, or on a
    genre word after it ("squid game", "blue lock")."""
    words, out = title.split(), set()
    content = set(_content(words, s))
    tail = content | (set(s["genre_words"]) - STOP - set(ARTICLES))
    for n in range(1, max_n + 1):
        for i in range(len(words) - n + 1):
            g = words[i:i + n]
            last_ok = g[-1] in content or (n >= 2 and g[-1] in tail)
            if g[0] in content and last_ok and len(" ".join(g)) >= 3 and not (n == 1 and g[0] in s["format_verbs"]):
                out.add(" ".join(g))
    return out


def _forms(topic: str) -> list[str]:
    """Padded strings that mean the topic is in a padded post text: words, plural, #joinedform."""
    joined = topic.replace(" ", "")
    forms = {f" {topic} ", f" {topic}s "}
    if " " in topic and len(joined) >= 6:
        forms |= {f" {joined} ", f" {joined}s "}
    return sorted(forms)


# ---------- Roblox side ----------

def roblox_games(snap: pd.DataFrame, as_of: date, s: dict) -> pd.DataFrame:
    """One row per experience seen in the window: latest name and players, players at the window start, created.

    snap: stg_roblox_games rows (signal_date, universe_id, game, players, created, and when collected
    creator_id, description).
    """
    cols = ["universe_id", "game", "title", "format", "subject", "ngrams", "players", "players_before",
            "first_seen", "days_seen", "created", "creator_id", "description"]
    if snap is None or snap.empty:
        return pd.DataFrame(columns=cols)
    df = snap.assign(signal_date=pd.to_datetime(snap["signal_date"]).dt.date)
    df = df[(df["signal_date"] <= as_of) & (df["signal_date"] > as_of - timedelta(days=s["window_days"]))]
    if df.empty:
        return pd.DataFrame(columns=cols)
    for c in ("creator_id", "description", "created"):
        if c not in df:
            df[c] = None
    df = df.sort_values("signal_date")
    g = df.groupby("universe_id")
    out = pd.DataFrame({
        "game": g["game"].last(), "players": g["players"].last(), "players_before": g["players"].first(),
        "first_seen": g["signal_date"].min(), "last_seen": g["signal_date"].max(), "days_seen": g["signal_date"].nunique(),
        "created": g["created"].min(), "creator_id": g["creator_id"].last(), "description": g["description"].last(),
    }).reset_index()
    out = out[out["last_seen"] == df["signal_date"].max()].drop(columns="last_seen")  # still tracked today
    parsed = out["game"].map(lambda n: parse_title(n, s))
    return out.assign(title=parsed.map(lambda p: p.title), format=parsed.map(lambda p: p.format),
                      subject=parsed.map(lambda p: p.subject), ngrams=parsed.map(lambda p: p.ngrams))[cols]


def adopters(games: pd.DataFrame, s: dict) -> pd.Series:
    """Independent adopter id per game: its creator when known, else a cluster of near-identical titles.

    "Steal a Brainrot" and "Steal a Brainrot 2" (or "... but you can fly") are one adopter; copycats from
    the same developer are one adopter once creator ids are collected.
    """
    ids, titles = {}, list(games["title"])
    parent = list(range(len(titles)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(titles)):
        for j in range(i + 1, len(titles)):
            a, b = titles[i], titles[j]
            prefix = len(a.split()) >= 2 and len(b.split()) >= 2 and (b.startswith(a + " ") or a.startswith(b + " "))
            if prefix or SequenceMatcher(None, a, b).ratio() >= s["copycat_similarity"]:
                parent[find(i)] = find(j)
    for i, (idx, creator) in enumerate(zip(games.index, games["creator_id"], strict=True)):
        ids[idx] = f"creator:{int(creator)}" if pd.notna(creator) else f"titles:{find(i)}"
    return pd.Series(ids)


def roblox_metrics(games: pd.DataFrame, s: dict, as_of: date) -> dict:
    """Roblox side of one topic: games, independent adopters, concentration, players, growth, novelty."""
    if games.empty:
        return {"n_games": 0, "n_independent": 0}
    adopter = adopters(games, s)
    share = adopter.value_counts(normalize=True)
    now, before = float(games["players"].fillna(0).sum()), float(games["players_before"].fillna(0).sum())
    created = pd.to_datetime(games["created"], utc=True, errors="coerce")
    new = (pd.Timestamp(as_of, tz="UTC") - created).dt.days <= s["new_game_days"]
    return {
        "n_games": len(games), "n_independent": int(adopter.nunique()),
        "top_adopter_share": round(float(share.iloc[0]), 2),
        "creator_known_share": round(float(games["creator_id"].notna().mean()), 2),
        "roblox_players": int(now), "roblox_players_before": int(before),
        "roblox_growth": round(math.log2((now + 1) / (before + 1)), 3),
        "roblox_days": int(games["days_seen"].max()),
        "new_game_share": round(float(new.mean()), 2) if created.notna().any() else np.nan,
        "first_roblox_seen": min(games["first_seen"]),
        "earliest_game_created": created.min().date() if created.notna().any() else None,
        "games": list(games.sort_values("players", ascending=False)["game"].str.strip().head(8)),
        "formats": sorted({f for f in games["format"] if isinstance(f, str)}),
    }


# ---------- external side ----------

def _alternation(words) -> re.Pattern:
    return re.compile(r" (" + "|".join(sorted({re.escape(w) for w in words if w}, key=len, reverse=True)) + r")(?= )")


def roblox_context(texts: pd.Series, titles: list[str], s: dict) -> tuple[pd.Series, pd.Series]:
    """(marker, titles): a Roblox marker word ("roblox", #robloxshorts) and the tracked game titles each padded
    text names (#joined forms map back to the title)."""
    marker = _alternation([m.lower() for m in s["roblox_markers"]])
    back = {t.replace(" ", ""): t for t in titles} | {t: t for t in titles}
    title_pat = _alternation(back) if back else None
    has_marker = texts.map(lambda t: bool(marker.search(t)))
    hits = texts.map(lambda t: tuple(sorted({back[x] for x in title_pat.findall(t)})) if title_pat else ())
    return has_marker, hits


def post_mentions(posts: pd.DataFrame, topics: list[str], titles: list[str], s: dict) -> pd.DataFrame:
    """One row per (topic, post) mention: source, author, date, Roblox marker, tracked game titles named,
    text key (to collapse copy-pasted texts) and the padded text (for the meaning check).

    posts: post_id, source, author, date, text. Matching is on whole words (and #joined forms), never substrings.
    """
    cols = ["topic", "post_id", "source", "author", "date", "marker", "titles", "text_key", "ntext"]
    if posts is None or posts.empty or not topics:
        return pd.DataFrame(columns=cols)
    p = posts.assign(ntext=" " + posts["text"].map(norm) + " ")
    p["author"] = p["author"].where(p["author"].notna() & (p["author"] != ""), p["post_id"])
    forms = pd.DataFrame([(t, f) for t in topics for f in _forms(t)], columns=["topic", "form"])
    con = duckdb.connect()
    con.register("p", p[["post_id", "source", "author", "date", "ntext"]])
    con.register("f", forms)
    out = con.execute("""select distinct f.topic, p.post_id, p.source, p.author, p.date, p.ntext
                         from p join f on contains(p.ntext, f.form)""").df()
    con.close()
    texts = out[["post_id", "ntext"]].drop_duplicates("post_id").set_index("post_id")["ntext"]
    marker, hits = roblox_context(texts, titles, s)
    out["marker"], out["titles"] = out["post_id"].map(marker), out["post_id"].map(hits)
    out["text_key"] = out["ntext"].str.slice(0, 80)
    out["date"] = pd.to_datetime(out["date"]).dt.date
    return out[cols]


def with_context(mentions: pd.DataFrame, own_titles: frozenset[str]) -> pd.DataFrame:
    """roblox_ctx per mention: a Roblox marker, or a tracked game other than the topic's own (for a game topic,
    its own title is the topic, so naming it isn't Roblox context by itself)."""
    if mentions.empty:
        return mentions.assign(roblox_ctx=pd.Series(dtype=bool))
    other = mentions["titles"].map(lambda ts: any(t not in own_titles for t in ts))
    return mentions.assign(roblox_ctx=mentions["marker"].astype(bool) | other)


def _share_using(texts: pd.Series, words: set[str]) -> float:
    """Share of padded texts containing at least one of the words."""
    if not len(texts) or not words:
        return 0.0
    pat = re.compile(r" (?:" + "|".join(re.escape(w) for w in words) + r") ")
    return float(texts.map(lambda t: bool(pat.search(t))).mean())


def profile(texts, skip: set[str], k: int, min_df: int = 2) -> tuple[set[str], float, set[str]]:
    """(the k words most often found with the topic, the top word's share of posts, every word) for comparing
    meanings.

    A high top share means the posts agree on one context ("git" in most "jujutsu" posts on Hacker News);
    a low one is everyday chatter around a name, which says nothing about a different meaning.
    """
    from collections import Counter

    from ..features import tokenize

    df, n = Counter(), 0
    for t in texts:
        n += 1
        df.update(set(tokenize(t)) - skip)
    top = [(w, c) for w, c in df.most_common(k) if c >= min_df]
    return {w for w, _ in top}, (top[0][1] / n if top and n else 0.0), set(df)


def level_matches(levels: pd.DataFrame, topics: list[str], s: dict | None = None) -> pd.DataFrame:
    """Non-post series (Wikipedia, Google Trends, GDELT, charts, Steam, Mastodon tags) whose name is the topic.

    Same key after normalization (match_key, so aliases count), or the topic as whole words inside a longer name:
    multi-word topics ("attack on titan" in "Attack on Titan: The Final Season") and rare single words ("huss" in
    the Google Trends series "huss huss huss", "brainrot" in "Italian brainrot"). Everyday single words must
    match the whole name ("egg" never matches "egg prices"), and so must single words on the Wikipedia top-1000
    list, which is full of people ("fisch" must not match "Jedd Fisch").
    levels: date, source, term, value.
    """
    cols = ["topic", "source", "term", "date", "value"]
    if levels is None or levels.empty or not topics:
        return pd.DataFrame(columns=cols)
    names = levels[["source", "term"]].drop_duplicates()
    names = names.assign(key=names["term"].map(match_key), padded=" " + names["term"].map(norm) + " ")
    by_key = names.groupby("key")
    rows = []
    for t in topics:
        k = match_key(t)
        hit = by_key.get_group(k) if k in by_key.groups else names.iloc[:0]
        if " " in t:
            hit = pd.concat([hit, names[names["padded"].str.contains(f" {t} ", regex=False)]])
        elif s is not None and not is_ambiguous(t, s):  # not in the open top-1000 list, full of surnames
            hit = pd.concat([hit, names[names["padded"].str.contains(f" {t} ", regex=False)
                                        & (names["source"] != "wikipedia_top")]])
        for r in hit.drop_duplicates(["source", "term"]).itertuples():
            rows.append((t, r.source, r.term))
    if not rows:
        return pd.DataFrame(columns=cols)
    m = pd.DataFrame(rows, columns=["topic", "source", "term"])
    return m.merge(levels[["source", "term", "date", "value"]], on=["source", "term"])[cols]


def _velocity(daily: pd.Series, as_of: date, s: dict) -> tuple[float, float, float]:
    """(recent per day, baseline per day, log2 growth) of a daily count, the same velocity as scoring.py."""
    recent_start = as_of - timedelta(days=s["recent_days"] - 1)
    base_start = as_of - timedelta(days=s["window_days"] - 1)
    r = daily[(daily.index >= recent_start) & (daily.index <= as_of)].sum() / s["recent_days"]
    days_base = (recent_start - base_start).days
    b = daily[(daily.index >= base_start) & (daily.index < recent_start)].sum() / max(days_base, 1)
    return float(r), float(b), float(np.log2((r + 1) / (b + 1)))


def family_evidence(topic: str, mentions: pd.DataFrame, levels: pd.DataFrame, as_of: date, s: dict,
                    level_velocity: dict | None = None, coverage: dict | None = None,
                    own_titles: frozenset[str] = frozenset(), reference: list[str] | None = None) -> pd.DataFrame:
    """Per external platform family: independent and Roblox-context accounts, first seen, growth, and
    whether it `counts` as independent evidence for this topic (see module docstring).

    Same meaning: a post family where under meaning_min_overlap of the posts use any of the top meaning_top_terms
    co-words of another platform or of the Roblox side (`reference`: game titles, descriptions and Roblox-context
    posts) is another meaning and doesn't count.
    "Jujutsu" on Hacker News (a version control tool: git, commits) shares nothing with the Roblox
    "Jujutsu Shenanigans" (the anime), so it doesn't confirm it.
    """
    rows, profiles = [], {}
    lv = levels[levels["date"] <= as_of] if not levels.empty else levels
    lv = lv[lv["value"] > 0] if not lv.empty else lv
    named = bool(len(lv) and lv["source"].map(family).isin(KNOWLEDGE_FAMILIES).any())
    ambiguous = is_ambiguous(topic, s, named=named)
    for fam, g in (lv.groupby(lv["source"].map(family)) if not lv.empty else []):
        daily = g.groupby("date")["value"].sum()
        r, b, v = _velocity(daily, as_of, s)
        vel = max((level_velocity or {}).get((src, t), v) for src, t in g[["source", "term"]].drop_duplicates().values)
        exact = (g["term"].map(match_key) == match_key(topic)).any()
        ok = not ambiguous or (" " in topic and exact)
        rows.append({"family": fam, "kind": "knowledge" if fam in KNOWLEDGE_FAMILIES else "level",
                     "independent": int(g["date"].nunique()), "roblox_context": 0,
                     "first_seen": g["date"].min(), "first_seen_any": g["date"].min(),
                     "recent_per_day": round(r, 2), "baseline_per_day": round(b, 2), "velocity": round(float(vel), 3),
                     "coverage_start": (coverage or {}).get(fam), "counts": bool(ok),
                     "note": "" if ok else "ambiguous name: match not counted",
                     "matched": sorted(set(g["term"]))[:3]})
    m = mentions[mentions["date"] <= as_of] if not mentions.empty else mentions
    m = with_context(m, own_titles) if not m.empty else m
    skip = set(topic.split()) | {w.lower() for w in s["roblox_markers"]} | EXTRA_STOP | {"roblox"}
    for fam, g in (m.groupby(m["source"].map(family)) if not m.empty else []):
        ind = g[~g["roblox_ctx"]]
        # one account counts once, and a text copy-pasted by many accounts counts once
        n_ind = min(ind["author"].nunique(), ind["text_key"].nunique())
        daily = ind.groupby("date")["author"].nunique()
        r, b, v = _velocity(daily, as_of, s)
        enough = (not ambiguous) and n_ind >= s["min_independent_authors"]
        if enough:
            texts = ind.drop_duplicates("text_key")["ntext"]
            profiles[fam] = (*profile(texts, skip, s["meaning_top_terms"]), texts)
        rows.append({"family": fam, "kind": "posts", "independent": int(n_ind),
                     "roblox_context": int(g.loc[g["roblox_ctx"], "author"].nunique()),
                     "first_seen": ind["date"].min() if len(ind) else None,
                     "first_seen_any": g["date"].min(), "recent_per_day": round(r, 2), "baseline_per_day": round(b, 2),
                     "velocity": round(v, 3), "coverage_start": (coverage or {}).get(fam), "counts": enough,
                     "note": "ambiguous name: posts not counted" if ambiguous and n_ind else "",
                     "context_terms": []})
    ref_texts = list(reference or []) + (list(m.loc[m["roblox_ctx"], "ntext"].drop_duplicates()) if len(m) else [])
    ref, _, ref_vocab = profile(ref_texts, skip, s["meaning_top_terms"], min_df=1 if len(ref_texts) < 10 else 2)
    for row in rows:
        fam = row["family"]
        if fam not in profiles:
            continue
        mine, _, _, texts = profiles[fam]
        row["context_terms"] = sorted(mine)[:10]
        # a comparator needs a few words of context: a lone game title ("attack on titan revolution") isn't one
        others = [p for f, (p, _, _, _) in profiles.items() if f != fam and len(p) >= 5] + ([ref] if len(ref) >= 5 else [])
        # share of this platform's posts that use any of another platform's (or the Roblox side's) top co-words
        overlap = max((_share_using(texts, p) for p in others), default=None)
        row["meaning_overlap"] = None if overlap is None else round(overlap, 2)
        if overlap is not None and row["independent"] >= 4 and overlap < s["meaning_min_overlap"]:
            row.update(counts=False, note=f"different meaning: {overlap:.0%} of its posts use the context words of "
                                          "other platforms or the Roblox games")
    return pd.DataFrame(rows)


# ---------- classification and scores ----------

FAMILY_COLS = ("family", "kind", "independent", "roblox_context", "first_seen", "velocity", "counts", "note",
               "coverage_start")


def _counting(fams: pd.DataFrame) -> pd.DataFrame:
    """The families that count as independent evidence (an object-dtype mask would select columns)."""
    return fams[fams["counts"].astype(bool)] if not fams.empty else fams


def _clip01(x: float) -> float:
    return float(min(max(x if np.isfinite(x) else 0.0, 0.0), 1.0))


def scores_for(r: dict, fams: pd.DataFrame) -> dict:
    """roblox_momentum, cultural_momentum, roblox_adoption (0-100) and their components (0-1)."""
    ind = _counting(fams)
    n_ind = int(r.get("n_independent", 0))
    rb = {"growth": _clip01(r.get("roblox_growth", 0) / 2),            # 4x players = 1
          "breadth": _clip01(math.log2(1 + n_ind) / math.log2(11)),    # 10 independent adopters = 1
          "novelty": _clip01(r.get("new_game_share", 0) or 0),
          "scale": _clip01(math.log10(1 + r.get("roblox_players", 0)) / 6)}  # 1M players = 1
    roblox = 100 * sum(ROBLOX_W[k] * v for k, v in rb.items()) if n_ind else 0.0
    authors = int(ind.loc[ind["kind"] == "posts", "independent"].sum()) if len(ind) else 0
    cu = {"breadth": _clip01(len(ind) / 3),
          "growth": _clip01(ind["velocity"].max() / 2) if len(ind) else 0.0,
          "volume": _clip01(math.log10(1 + authors) / 3),               # 1,000 independent accounts = 1
          "knowledge": float(bool(len(ind) and (ind["kind"] == "knowledge").any()))}
    culture = 100 * sum(CULTURE_W[k] * v for k, v in cu.items()) if len(ind) else 0.0
    presence = 1.0 if cu["knowledge"] else _clip01(len(ind) / 2)
    first_ext = r.get("first_external_seen")
    created = r.get("earliest_game_created")
    ad = {"breadth": rb["breadth"], "growth": rb["growth"],
          "recency": float(bool(first_ext and created and created >= first_ext)) or rb["novelty"]}
    adoption = 100 * presence * sum(ADOPT_W[k] * v for k, v in ad.items()) if n_ind and len(ind) else 0.0
    return {"roblox_momentum": round(roblox, 1), "cultural_momentum": round(culture, 1),
            "roblox_adoption": round(adoption, 1),
            "roblox_components": {k: round(v, 2) for k, v in rb.items()},
            "cultural_components": {k: round(v, 2) for k, v in cu.items()},
            "adoption_components": {k: round(v, 2) for k, v in ad.items()}}


def timing(r: dict, fams: pd.DataFrame, min_days: int = 7) -> dict:
    """First external activity vs first Roblox activity, only when our history can tell which came first."""
    ind = _counting(fams)
    first_ext = min(ind["first_seen"].dropna()) if len(ind) and ind["first_seen"].notna().any() else None
    # the latest start among the platforms that count: before it, at least one of them couldn't have seen the topic
    cov = max(ind["coverage_start"].dropna()) if len(ind) and ind["coverage_start"].notna().any() else None
    created = r.get("earliest_game_created")
    out = {"first_external_seen": first_ext, "external_coverage_start": cov, "roblox_lag_days": None, "order": "unknown"}
    if first_ext is None or not r.get("n_games"):
        out["timing_note"] = "no independent external activity" if r.get("n_games") else "no Roblox games"
        return out
    if created is None:
        out["timing_note"] = "game creation dates not collected yet"
    elif cov is not None and created < cov:
        out["timing_note"] = (f"Roblox game created {created:%b %d %Y}, before our external history starts "
                              f"({cov:%b %d}): order unknown")
    else:
        lag = (created - first_ext).days
        # Only call Roblox first when the gap is clear, our external history began well before the game,
        # and no encyclopedia/media list already names the topic (those mean it was established elsewhere).
        known = bool((ind["kind"] == "knowledge").any())
        clear = lag <= -min_days and cov is not None and (created - cov).days >= 2 * min_days and not known
        out.update(roblox_lag_days=lag, order="external_first" if lag > 0 else "roblox_first" if clear else "unknown")
        out["timing_note"] = (f"first Roblox game {abs(lag)} days {'after' if lag > 0 else 'before'} the first "
                              "independent external mention in our data (timing only, not origin)"
                              + ("" if lag > 0 or clear else "; too close or already established elsewhere to order"))
    return out


def classify(r: dict, fams: pd.DataFrame, s: dict) -> dict:
    """Scope, confidence, lifecycle and the reasons, from one topic's Roblox metrics and external evidence."""
    ind = _counting(fams)
    n_ext, n_ind = len(ind), int(r.get("n_independent", 0))
    knowledge = bool(n_ext and (ind["kind"] == "knowledge").any())
    rbx_strong = n_ind >= s["native_min_independent"] or r.get("roblox_players", 0) >= s["native_min_players"]
    ctx = fams[fams["roblox_context"] > 0]["family"].tolist() if not fams.empty else []
    ambiguous = r["kind"] != "format" and is_ambiguous(r["topic"], s)
    why, spread = [], ""
    ext_names = ", ".join(ind["family"]) if n_ext else ""
    if r["kind"] == "format":
        # one game is a title, not a format wave: a format needs independent adopters
        scope = ("roblox_native" if n_ind >= s["native_min_independent"] else
                 "emerging_unconfirmed" if n_ind else "uncertain")
        why.append(f"Roblox title format used by {r.get('n_games', 0)} games from {n_ind} independent adopters; "
                   "a format is a template, its subjects are classified separately")
    elif n_ext >= s["cross_min_families"] or (n_ext >= 1 and knowledge and n_ind and r["kind"] != "game"):
        why.append(f"independent activity on {n_ext} external platform(s): {ext_names}")
        if n_ind and (r["kind"] == "game" or r.get("order") == "roblox_first"):
            scope, spread = "cross_platform", "spreading_beyond_roblox"
            why.append("a Roblox game or Roblox-first topic now discussed independently outside Roblox"
                       + (" (Roblox seen first; timing only, not proof of origin)" if r.get("order") == "roblox_first" else ""))
        elif n_ind:
            scope, spread = "broader_trend_adopted_by_roblox", "adopted_by_roblox"
            why.append(f"{r['n_games']} Roblox game(s) from {n_ind} independent adopter(s) use it")
        else:
            scope = "cross_platform"
    elif n_ext == 1:
        scope = "emerging_unconfirmed"
        why.append(f"independent activity on one external platform only ({ext_names})"
                   + (f", plus {r['n_games']} Roblox game(s)" if n_ind else ""))
    elif n_ind and rbx_strong:
        scope = "roblox_native"
        why.append(f"{r['n_games']} Roblox game(s) from {n_ind} independent adopter(s), "
                   f"{r.get('roblox_players', 0):,} players, no independent external activity")
    elif n_ind:
        scope = "emerging_unconfirmed"
        why.append(f"one small Roblox game cluster ({r.get('roblox_players', 0):,} players), nothing outside Roblox")
    else:
        scope = "uncertain"
        why.append("no Roblox games and no independent external activity")
    if ctx and scope in ("roblox_native", "emerging_unconfirmed"):
        spread = spread or "roblox_content_outside"
        why.append("shared outside Roblox only as Roblox content (" + ", ".join(ctx) + ")")
    if ambiguous:
        why.append("everyday name: posts using the same words are not counted as confirmation")
    if r.get("kind") == "board":
        why.append("on today's main leaderboard")
    return {"scope": scope, "spread": spread, "reasons": why, **_confidence(scope, r, ind, ambiguous)}


def _confidence(scope: str, r: dict, ind: pd.DataFrame, ambiguous: bool) -> dict:
    notes, n_ind = [], int(r.get("n_independent", 0))
    short = r.get("n_games") and r.get("roblox_days", 0) < 3
    if short:
        notes.append(f"Roblox history {r.get('roblox_days', 0)} day(s)")
    if r.get("n_games") and r.get("creator_known_share", 0) < 0.5:
        notes.append("creators unknown: copycats grouped by title similarity")
    if scope in ("emerging_unconfirmed", "uncertain") or (ambiguous and scope != "roblox_native"):
        level = "low"
    elif scope in ("cross_platform", "broader_trend_adopted_by_roblox"):
        strong = len(ind) >= 3 or (len(ind) >= 2 and (ind["kind"] == "knowledge").any())
        level = "high" if strong and not short else "medium"
    else:  # roblox_native: absence outside Roblox is only as good as our coverage
        level = "high" if n_ind >= 3 and not short and (r["kind"] == "format" or not ambiguous) else "medium"
    return {"confidence": level, "confidence_notes": notes}


def lifecycle(r: dict, ind: pd.DataFrame, as_of: date, s: dict) -> str:
    """emerging / established / declining, or insufficient_history when neither side has a week of data."""
    ext_days = (as_of - r["first_external_seen"]).days if r.get("first_external_seen") else 0
    if r.get("roblox_days", 0) < 3 and ext_days < 7:
        return "insufficient_history"
    v = max([*ind["velocity"].tolist(), r.get("roblox_growth", -9) if r.get("n_games") else -9]) if len(ind) else \
        r.get("roblox_growth", 0)
    new = (r.get("new_game_share") or 0) >= 0.5 or (r.get("first_external_seen") and ext_days < s["recent_days"] + 4)
    if v >= 0.32 or new:
        return "emerging"
    return "declining" if v <= -0.32 else "established"


# ---------- candidates and the whole run ----------

def candidate_topics(games: pd.DataFrame, board_terms: list[str], knowledge_names: set[str], s: dict) -> pd.DataFrame:
    """topic, kind (format / game / topic / board) and the Roblox games (index labels) that use it.

    topic: a title n-gram shared by 2+ independent games, or matching an encyclopedic/media name or a board term.
    Sub-phrases used by exactly the same games as a longer phrase are dropped ("pixel" when only "anime pixel
    legends" has it).
    """
    rows = []
    for fmt, g in games[games["format"].notna()].groupby("format"):
        rows.append((fmt, "format", list(g.index)))
    big = games[games["players"].fillna(0) >= s["game_min_players"]]
    for idx, g in big.iterrows():
        if g["title"]:
            rows.append((g["title"], "game", [idx]))
    # A big game's subject ("squid game" in "Squid Game X", "brainrot" in "Steal a Brainrot") is a candidate
    # underlying topic, linked to every game whose title uses it.
    subjects = {g["subject"] for _, g in big.iterrows() if g["subject"] and g["subject"] != g["title"]
                and _content(g["subject"].split(), s)}
    by_gram = defaultdict(list)
    for idx, grams in games["ngrams"].items():
        for gram in grams:
            by_gram[gram].append(idx)
    adopter = adopters(games, s) if len(games) else pd.Series(dtype=object)
    board = {match_key(t) for t in board_terms}
    grams = {}
    for gram, idxs in by_gram.items():
        shared = adopter.loc[idxs].nunique() >= 2
        named = gram in knowledge_names or match_key(gram) in board or gram in subjects
        if shared or named:
            grams[gram] = frozenset(idxs)
    for gram, idxs in grams.items():
        if any(len(other) > len(gram) and f" {gram} " in f" {other} " and grams[other] == idxs for other in grams):
            continue
        rows.append((gram, "topic", sorted(idxs)))
    for t in board_terms:
        padded = {i: f" {x} " for i, x in games["title"].items()}
        nt = norm(t)
        rows.append((t, "board", [i for i, x in padded.items() if nt and f" {nt} " in x]))
    df = pd.DataFrame(rows, columns=["topic", "kind", "game_idx"])
    # one row per name: board > topic > game > format
    order = {"board": 0, "topic": 1, "game": 2, "format": 3}
    df = df.assign(_o=df["kind"].map(order), _k=df["topic"].map(lambda x: match_key(x) if "..." not in x else x))
    return df.sort_values("_o").drop_duplicates("_k").drop(columns=["_o", "_k"]).reset_index(drop=True)


@dataclass
class Inputs:
    roblox: pd.DataFrame                    # stg_roblox_games
    posts: pd.DataFrame                     # post_id, source, author, date, text
    levels: pd.DataFrame                    # date, source, term, value (non-post signals + wikipedia_top)
    board: pd.DataFrame | None = None       # today's leaderboard (term, sources, trend_score)
    trend_scores: pd.DataFrame | None = None


def run(inp: Inputs, as_of: date, s: dict | None = None) -> dict[str, pd.DataFrame]:
    """Classify every candidate topic as of a day. Pure: returns the marts, writes nothing."""
    s = settings(s)
    games = roblox_games(inp.roblox, as_of, s)
    board = inp.board if inp.board is not None and not inp.board.empty else pd.DataFrame(columns=["term", "sources"])
    levels = inp.levels[inp.levels["source"] != "roblox_players"] if not inp.levels.empty else inp.levels
    knowledge = levels[levels["source"].map(family).isin(KNOWLEDGE_FAMILIES)] if not levels.empty else levels
    knowledge_names = set(knowledge["term"].map(norm)) if not knowledge.empty else set()
    cands = candidate_topics(games, list(board["term"]), knowledge_names, s)
    if cands.empty:
        return {"trend_scope": pd.DataFrame(), "trend_scope_platforms": pd.DataFrame(), "trend_scope_daily": pd.DataFrame()}
    # Rank before the expensive matching: board terms, then by players.
    cands["players"] = cands["game_idx"].map(lambda ix: float(games.loc[ix, "players"].fillna(0).sum()) if ix else 0.0)
    cands = (cands.assign(_b=cands["kind"] != "board").sort_values(["_b", "players"], ascending=[True, False])
             .drop(columns="_b").head(s["max_topics"]).reset_index(drop=True))
    titles = [t for t in games.loc[games["players"].fillna(0) >= s["game_min_players"], "title"]
              if len(t.split()) >= 2 and len(t) >= 8] if s["title_context"] else []
    topics = [t for t in cands["topic"] if "..." not in t]
    posts = inp.posts[inp.posts["date"] <= as_of] if not inp.posts.empty else inp.posts
    mentions = post_mentions(posts, topics, titles, s)
    lvl = level_matches(levels, topics, s)
    coverage = {}
    for df in (posts, levels):
        if not df.empty:
            for fam, d in df.groupby(df["source"].map(family))["date"].min().items():
                coverage[fam] = min(d, coverage.get(fam, d))
    lv_vel = {}
    if inp.trend_scores is not None and not inp.trend_scores.empty:
        lv_vel = inp.trend_scores.set_index(["source", "term"])["velocity"].to_dict()
    board_src = dict(zip(board["term"], board["sources"], strict=True)) if len(board) else {}
    m_by, l_by = dict(tuple(mentions.groupby("topic"))), dict(tuple(lvl.groupby("topic")))
    rows, plat, daily = [], [], []
    empty_m, empty_l = mentions.iloc[:0], lvl.iloc[:0]
    for c in cands.itertuples():
        g = games.loc[c.game_idx] if c.game_idx else games.iloc[:0]
        r = {"topic": c.topic, "kind": c.kind, **roblox_metrics(g, s, as_of)}
        own = frozenset(g["title"]) if c.kind == "game" else frozenset()
        ref = list(g["title"]) + [d for d in g["description"] if isinstance(d, str)]
        fams = family_evidence(c.topic, m_by.get(c.topic, empty_m), l_by.get(c.topic, empty_l), as_of, s, lv_vel,
                               coverage, own, ref)
        if c.kind == "board":  # the leaderboard's own sources already passed the production bar
            have = set(fams["family"]) if not fams.empty else set()
            extra = [{"family": f, "kind": "knowledge" if f in KNOWLEDGE_FAMILIES else "leaderboard", "independent": 1,
                      "roblox_context": 0, "first_seen": None, "velocity": float(board.set_index("term").loc[c.topic, "velocity"])
                      if "velocity" in board else 0.0, "counts": True, "note": "leaderboard source"}
                     for f in sorted({family(x) for x in board_src.get(c.topic, [])} - have - {"roblox_players"})]
            fams = pd.concat([fams, pd.DataFrame(extra)], ignore_index=True) if extra else fams
            if not fams.empty:
                fams.loc[fams["family"].isin({family(x) for x in board_src.get(c.topic, [])}), "counts"] = True
        if fams.empty:
            fams = pd.DataFrame(columns=["family", "kind", "independent", "roblox_context", "first_seen", "velocity",
                                         "counts", "note", "coverage_start"])
        for col in FAMILY_COLS:  # board-only rows and empty frames lack some columns
            if col not in fams:
                fams[col] = None
        r.update(timing(r, fams, s["order_min_days"]))
        r.update(classify(r, fams, s))
        r.update(scores_for(r, fams))
        ind = _counting(fams)
        if c.kind == "topic" and r.get("n_independent", 0) <= 1 and ind.empty:
            continue  # one game's subject with nothing outside Roblox: the game's own row says it all
        r["generic_name"] = c.kind != "format" and is_ambiguous(c.topic, s, named=bool(
            len(ind) and (ind["kind"] == "knowledge").any()))
        r["lifecycle"] = lifecycle(r, ind, as_of, s)
        r["platforms"] = sorted(set(ind["family"]) | ({"roblox"} if r.get("n_independent") else set()))
        r["roblox_context_platforms"] = sorted(fams.loc[fams["roblox_context"] > 0, "family"]) if len(fams) else []
        r["external_phrases"] = sorted({t for ms in fams.get("matched", pd.Series(dtype=object)).dropna() for t in ms})[:5]
        rows.append(r)
        plat.append(fams.assign(topic=c.topic))
        daily.append(_daily(c.topic, g, inp.roblox, with_context(m_by.get(c.topic, empty_m), own),
                            l_by.get(c.topic, empty_l), as_of, s))
    out = pd.DataFrame(rows)
    out["as_of"] = as_of
    out = out.sort_values(["cultural_momentum", "roblox_momentum"], ascending=False).reset_index(drop=True)
    platforms = pd.concat(plat, ignore_index=True).drop(columns=["matched"], errors="ignore")
    platforms["as_of"] = as_of
    return {"trend_scope": out, "trend_scope_platforms": platforms,
            "trend_scope_daily": pd.concat(daily, ignore_index=True) if daily else pd.DataFrame()}


def _daily(topic, games, snap, mentions, levels, as_of, s) -> pd.DataFrame:
    """Per-day activity for the lifecycle chart: Roblox players, independent and Roblox-context accounts."""
    start = as_of - timedelta(days=s["window_days"] - 1)
    parts = []
    if len(games) and snap is not None and not snap.empty:
        sn = snap[snap["universe_id"].isin(games["universe_id"])]
        sn = sn.assign(date=pd.to_datetime(sn["signal_date"]).dt.date)
        sn = sn[(sn["date"] >= start) & (sn["date"] <= as_of)]
        parts.append(sn.groupby("date")["players"].sum().rename("value").reset_index().assign(platform="roblox",
                                                                                              measure="players"))
    if len(mentions):
        mm = mentions[(mentions["date"] >= start) & (mentions["date"] <= as_of)]
        for ctx, g in mm.groupby("roblox_ctx"):
            d = g.groupby([g["source"].map(family).rename("platform"), "date"])["author"].nunique()
            parts.append(d.rename("value").reset_index().assign(measure="roblox-context accounts" if ctx else "accounts"))
    if len(levels):
        lv = levels[(levels["date"] >= start) & (levels["date"] <= as_of)]
        d = lv.groupby([lv["source"].map(family).rename("platform"), "date"])["value"].sum()
        parts.append(d.rename("value").reset_index().assign(measure="level"))
    if not parts:
        return pd.DataFrame(columns=["topic", "date", "platform", "measure", "value"])
    return pd.concat(parts, ignore_index=True).assign(topic=topic)[["topic", "date", "platform", "measure", "value"]]


# ---------- warehouse I/O ----------

def load_inputs(as_of: date, read=None) -> Inputs:
    """Everything `run` needs from the warehouse and today's marts."""
    from .. import storage
    from .score import _read

    read = read or _read
    snap = read("select * from stg_roblox_games")
    posts = read("""select post_id, source, author, post_date as date, text from stg_posts where post_date <= ?""",
                 [as_of])
    levels = read("""select signal_date as date, source, term, value from fct_term_signals
                     where docs is null and signal_date <= ?
                     union all
                     select signal_date, 'wikipedia_top', term, views from stg_wiki_top where signal_date <= ?""",
                  [as_of, as_of])
    for df in (posts, levels):
        df["date"] = pd.to_datetime(df["date"]).dt.date

    def mart(name):
        p = storage.MARTS_DIR / f"{name}.parquet"
        return pd.read_parquet(p) if p.exists() else pd.DataFrame()
    board = mart("leaderboard")
    if not board.empty and pd.to_datetime(board["as_of"]).dt.date.iloc[0] != as_of:
        board = board.iloc[:0]  # yesterday's board doesn't describe this day
    return Inputs(snap, posts, levels, board, mart("trend_scores"))


SCOPE_COLS_STR = ("reasons", "confidence_notes", "games", "formats", "platforms", "roblox_context_platforms",
                  "external_phrases")


def write(marts: dict[str, pd.DataFrame]) -> None:
    from .. import storage

    for name, df in marts.items():
        storage.write_mart(name, df)
    scope = marts.get("trend_scope")
    if scope is None or scope.empty:
        return
    path = storage.MARTS_DIR / "trend_scope_history.parquet"
    cols = ["as_of", "topic", "kind", "scope", "confidence", "roblox_momentum", "cultural_momentum", "roblox_adoption"]
    hist = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=cols)
    hist = hist[pd.to_datetime(hist["as_of"]).dt.date != scope["as_of"].iloc[0]]
    pd.concat([d for d in (hist, scope[cols]) if not d.empty], ignore_index=True).to_parquet(path, index=False)


def transitions(history: pd.DataFrame) -> pd.DataFrame:
    """Topics whose scope changed between their last two runs (classification is re-done every day)."""
    if history is None or history.empty:
        return pd.DataFrame(columns=["topic", "kind", "before", "after", "as_of"])
    h = history.sort_values("as_of").groupby(["topic", "kind"]).tail(2)
    pairs = h.groupby(["topic", "kind"]).agg(before=("scope", "first"), after=("scope", "last"), as_of=("as_of", "last"),
                                             n=("scope", "size")).reset_index()
    return pairs[(pairs["n"] == 2) & (pairs["before"] != pairs["after"])].drop(columns="n")


def main(argv=None) -> None:
    from .score import default_as_of

    ap = argparse.ArgumentParser(description="Classify trend scope (Roblox-native vs cross-platform).")
    ap.add_argument("--as-of", type=date.fromisoformat, default=None)
    ap.add_argument("--no-write", action="store_true", help="print a summary, write no marts")
    a = ap.parse_args(argv)
    as_of = a.as_of or default_as_of()
    marts = run(load_inputs(as_of), as_of)
    df = marts["trend_scope"]
    if not a.no_write:
        write(marts)
    print(f"as of {as_of}: {len(df)} topics")
    if not df.empty:
        print(df.groupby(["kind", "scope"]).size().unstack(fill_value=0).to_string())


if __name__ == "__main__":
    main()
