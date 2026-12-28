"""Shorts term identifier: which words and phrases are rising in YouTube Shorts titles, tags,
hashtags and descriptions, per category. Works from the first day of data, unlike the main
leaderboard, which waits for 10 days of history.

For each category, over the Shorts uploaded in the last `recent_days`:

1. Terms     each Short gives terms from its title, tags (one at a time, so bigrams never join two
             tags), hashtags and cleaned description, with the same tokenizer as everything else
             (trendscope.features). Phrase-mode categories also get 3-4 word phrases.
2. Weight    a channel counts 1 for a term in its title, tags or hashtags (what the creator chose to
             label the video with) and `description_weight` (0.5) when it's only in the description.
             Each channel counts once per term, so one creator re-using a tag can't make a trend, and
             at least 2 channels must use it outside the description. Hashtags written as one word
             merge with the spaced term (#icecream counts as "ice cream").
3. Filters   the shared blocklist, search queries (every result of "blind box" says "blind box"),
             everyday English words, hashtag boilerplate (#shortsfeed, #viralvideo), non-English Shorts,
             terms no recent title says (pasted tag blocks; config/phrases.txt terms are exempt), and terms
             that aren't at least 2x more common in this category than across all categories.
             Terms found in (almost) the same Shorts collapse into the best-scored one.
4. Rising    once a category has `min_baseline_days` of older uploads, a term's share of channels now
             is compared with its share in the 4 weeks before (smoothed by one channel). Terms below
             `min_lift` are steady, not rising, and are dropped. Before that the status is
             "warming up" and terms rank on breadth and views alone.
5. Score     log2(1 + weighted channels) x log10(10 + views/day of its Shorts) x log2(1 + lift),
             scaled so the top term is 100.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

from .. import storage
from ..config import load_config
from ..features import extract_terms, phrase_categories, raw_tokens, tokenize
from ..ingest.youtube import HASHTAG
from . import quality, scoring

log = logging.getLogger(__name__)

DEFAULTS = {
    "recent_days": 3,
    "baseline_days": 28,
    "min_baseline_days": 7,
    "min_channels": 3,
    "description_weight": 0.5,
    "min_lift": 1.5,
    "min_specificity": 2.0,
    "min_titles": 1,
    "top_k": 60,
    "max_per_category": 10,
}
FIELDS = ("title", "tags", "hashtags", "description")
# Hashtag boilerplate: #shortsfeed, #viralvideo, #robloxshorts, #funnymemes are labels, not topics.
BOILERPLATE_PARTS = ("shorts", "ytshort", "viral", "video", "trend", "fyp", "foryou", "youtube", "tiktok", "reels",
                     "subscribe", "explore", "feed", "memes")
# Two terms found in (almost) the same Shorts are one trend: "cool tools" / "transform home".
SAME_SHORTS = 0.8
# Other languages Shorts searches commonly return despite relevanceLanguage=en.
OTHER_LANGS = ("es", "pt", "fr", "de", "it", "id", "tr", "nl", "pl")


def settings() -> dict:
    return {**DEFAULTS, **(load_config().get("youtube_terms") or {})}


@lru_cache(maxsize=100_000)
def _zipf(word: str, lang: str) -> float:
    from wordfreq import zipf_frequency
    return zipf_frequency(word, lang)


def looks_english(text: str, language: str | None = None) -> bool:
    """YouTube's language field when the creator set it, else a word-frequency vote (hashtags ignored)."""
    if language:
        return language.lower().startswith("en")
    text = HASHTAG.sub(" ", text)
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return True
    if sum(c.isascii() for c in letters) / len(letters) < 0.8:  # Cyrillic, Devanagari, CJK, Arabic...
        return False
    words = [w for w in raw_tokens(text) if any(c.isalpha() for c in w)][:40]
    if len(words) < 3:
        return True
    en = sum(_zipf(w, "en") for w in words)
    return en >= max(sum(_zipf(w, lang) for w in words) for lang in OTHER_LANGS)


def short_terms(title: str, tags, hashtags, description: str, phrases: bool = False) -> dict[str, set[str]]:
    """Terms per field for one Short. Hashtags are taken out of the title so no bigram spans them."""
    title = HASHTAG.sub(" | ", title)
    tag_terms = set().union(*(extract_terms(t, phrases=phrases) for t in tags)) if len(tags) else set()
    hash_terms = {h for h in (str(h).lower() for h in hashtags) if tokenize(h) == [h]}
    return {
        "title": extract_terms(title, phrases=phrases),
        "tags": tag_terms,
        "hashtags": hash_terms,
        "description": extract_terms(description, phrases=phrases) if description else set(),
    }


def _keep_term(term: str, block, queries) -> bool:
    if term in quality.allowlist():
        return True
    if " " not in term and any(p in term for p in BOILERPLATE_PARTS):
        return False
    return not (quality._covered(term, block) or quality._searched(term, queries) or quality.is_common_word(term))


def _drop_same_shorts(df: pd.DataFrame, videos: dict) -> pd.DataFrame:
    """Keep the best-scored of terms that come from (almost) the same Shorts. df is sorted by score."""
    kept, kept_sets = [], []
    for i, r in df.iterrows():
        vs = videos[(r["category"], r["term"])]
        if any(len(vs & k) >= SAME_SHORTS * min(len(vs), len(k)) for k in kept_sets):
            continue
        kept.append(i)
        kept_sets.append(vs)
    return df.loc[kept]


def term_rows(shorts: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """One row per (Short, term): the term's weight for that Short and the fields it came from."""
    block, queries, phrase_cats = quality.blocklist(), quality.query_terms(), phrase_categories()
    rows = []
    for s in shorts.itertuples():
        fields = short_terms(s.title, s.tags, s.hashtags, s.description, phrases=s.category in phrase_cats)
        by_term = defaultdict(set)
        for field, terms in fields.items():
            for t in terms:
                by_term[t].add(field)
        for term, found in by_term.items():
            if not _keep_term(term, block, queries):
                continue
            weight = cfg["description_weight"] if found == {"description"} else 1.0
            rows.append((s.video_id, s.category, s.channel, s.date, term, weight, *(f in found for f in FIELDS)))
    df = pd.DataFrame(rows, columns=["video_id", "category", "channel", "date", "term", "weight", *FIELDS])
    return _merge_joined_forms(df)


def _merge_joined_forms(rows: pd.DataFrame) -> pd.DataFrame:
    """#icecream and #robloxanimation are "ice cream" and "roblox animation": count them as one term."""
    if rows.empty:
        return rows
    spaced = rows.loc[rows["term"].str.contains(" ", regex=False), ["category", "term"]].drop_duplicates()
    joined = {(c, t.replace(" ", "")): t for c, t in zip(spaced["category"], spaced["term"], strict=True)}
    rows["term"] = [joined.get((c, t), t) for c, t in zip(rows["category"], rows["term"], strict=True)]
    return (rows.groupby(["video_id", "category", "channel", "date", "term"], as_index=False)
                .agg(weight=("weight", "max"), **{f: (f, "any") for f in FIELDS}))


def _weighted_channels(rows: pd.DataFrame) -> pd.DataFrame:
    """Per (category, term): each channel once, at its strongest weight. `labeled_channels` counts
    channels that put the term in a title, tag or hashtag (not just the description)."""
    per_channel = rows.groupby(["category", "term", "channel"])["weight"].max()
    return per_channel.groupby(["category", "term"]).agg(
        weighted_channels="sum", channels="size", labeled_channels=lambda w: int((w == 1.0).sum()))


def rising_terms(shorts: pd.DataFrame, as_of: date | None = None, cfg: dict | None = None) -> pd.DataFrame:
    """Score terms in Shorts metadata. `shorts` needs video_id, category, channel, date, title, tags,
    hashtags, description, language, views_per_day, url. Pure (no reads or writes)."""
    cfg = {**DEFAULTS, **(cfg or {})}
    if shorts.empty:
        return pd.DataFrame()
    shorts = shorts.copy()
    shorts["date"] = pd.to_datetime(shorts["date"]).dt.date
    as_of = as_of or shorts["date"].max()
    recent_start = as_of - timedelta(days=cfg["recent_days"] - 1)
    base_start = recent_start - timedelta(days=cfg["baseline_days"])
    shorts = shorts[(shorts["date"] >= base_start) & (shorts["date"] <= as_of) & (shorts["category"] != "trending")]
    english = [looks_english(" ".join([str(t), *map(str, tg)]), lang)
               for t, tg, lang in zip(shorts["title"], shorts["tags"], shorts["language"], strict=True)]
    shorts = shorts[english]
    if shorts.empty:
        return pd.DataFrame()

    rows = term_rows(shorts, cfg)
    if rows.empty:
        return pd.DataFrame()
    is_recent = rows["date"] >= recent_start
    now, base = rows[is_recent], rows[~is_recent]
    if now.empty:
        return pd.DataFrame()

    df = _weighted_channels(now)
    # Description-only words ("up's downs" in one network's boilerplate) need creators labeling them too.
    df = df[(df["channels"] >= cfg["min_channels"]) & (df["labeled_channels"] >= 2)]
    if df.empty:
        return pd.DataFrame()

    recent_shorts = shorts[shorts["date"] >= recent_start]
    n_now = recent_shorts.groupby("category")["channel"].nunique()
    df = df.reset_index()
    df["share"] = df["weighted_channels"] / df["category"].map(n_now)

    # Specificity: a term in every category ("asmr", "pov") isn't this category's trend.
    avg_share = df.groupby("term")["share"].sum() / len(n_now)
    df = df[df["share"] >= cfg["min_specificity"] * df["term"].map(avg_share)] if len(n_now) >= 3 else df

    # Rising vs the category's older uploads, once there are enough of them.
    old = shorts[shorts["date"] < recent_start]
    base_days = old.groupby("category")["date"].nunique()
    n_base = old.groupby("category")["channel"].nunique()
    base_w = _weighted_channels(base)["weighted_channels"] if not base.empty else pd.Series(dtype=float)
    df["baseline_channels"] = [float(base_w.get((c, t), 0.0)) for c, t in zip(df["category"], df["term"], strict=True)]
    has_base = df["category"].map(base_days).fillna(0) >= cfg["min_baseline_days"]
    nb, nn = df["category"].map(n_base), df["category"].map(n_now)
    lift = ((df["weighted_channels"] + 1) / nn) / ((df["baseline_channels"] + 1) / nb)
    df["lift"] = lift.where(has_base)
    df["status"] = np.select([~has_base, df["baseline_channels"] == 0], ["warming up", "new"], "rising")
    df = df[~has_base | (df["lift"] >= cfg["min_lift"])]
    if df.empty:
        return pd.DataFrame()

    # Reach and where the term was found, from the recent Shorts.
    now = now.merge(df[["category", "term"]], on=["category", "term"])
    now = now.merge(recent_shorts[["video_id", "title", "url", "views_per_day"]].drop_duplicates("video_id"),
                    on="video_id", suffixes=("", "_short"))
    now["views_per_day"] = now["views_per_day"].fillna(0).clip(lower=0)
    reach = now.groupby(["category", "term"]).agg(
        shorts=("video_id", "nunique"), views_per_day=("views_per_day", "sum"),
        median_views_per_day=("views_per_day", "median"), **{f"in_{f}": (f, "sum") for f in FIELDS})
    df = df.merge(reach.reset_index(), on=["category", "term"])
    # Tags are pasted in blocks under unrelated videos ("2024tech", "customerservice"): someone has to say it.
    df = df[(df["in_title"] >= cfg["min_titles"]) | df["term"].isin(quality.allowlist())]
    if df.empty:
        return pd.DataFrame()
    df["found_in"] = [" · ".join(f"{f} {int(r[f'in_{f}'])}" for f in FIELDS if r[f"in_{f}"])
                      for _, r in df.iterrows()]
    top = now.sort_values("views_per_day", ascending=False).drop_duplicates(["category", "term"])
    df = df.merge(top[["category", "term", "title_short", "url"]].rename(
        columns={"title_short": "example_title", "url": "example_url"}), on=["category", "term"], how="left")

    momentum = np.log2(1 + df["lift"].fillna(1.0))
    raw = np.log2(1 + df["weighted_channels"]) * np.log10(10 + df["views_per_day"]) * momentum
    df["trend_score"] = (100 * raw / raw.max()).round(1)
    df["recent_docs"] = df["weighted_channels"]  # for scoring._drop_subsumed
    # Ties (terms from the same Shorts) go to the term creators label in more ways ("dubai chocolate", in
    # titles and #dubaichocolate, over "chocolate bar", in titles only).
    df["_fields"] = df[[f"in_{f}" for f in FIELDS]].gt(0).sum(axis=1)
    df = df.sort_values(["trend_score", "_fields"], ascending=False)
    df = pd.concat([scoring._drop_subsumed(g) for _, g in df.groupby("category")], ignore_index=True)
    videos = now.groupby(["category", "term"])["video_id"].agg(set).to_dict()
    df = _drop_same_shorts(df.sort_values(["trend_score", "_fields"], ascending=False), videos)
    # Watchlist phrases (config/phrases.txt) that passed every filter above are always shown: while a category
    # is warming up the ranking is by size alone, so broad tags ("roblox animation") fill the top 10 and a
    # format in a handful of channels ("in this town", 3 channels, rank 23) would otherwise never appear.
    df = df.sort_values("trend_score", ascending=False)
    watched = df["term"].isin(quality.allowlist())
    capped = df.groupby("category").head(cfg["max_per_category"]).head(cfg["top_k"])
    df = pd.concat([capped, df[watched & ~df.index.isin(capped.index)]]).sort_values("trend_score", ascending=False)
    df["as_of"] = as_of
    cols = ["category", "term", "trend_score", "status", "channels", "weighted_channels", "shorts",
            "views_per_day", "median_views_per_day", "lift", "baseline_channels", "found_in",
            "example_title", "example_url", "as_of"]
    return df[cols].reset_index(drop=True)


# ---------- warehouse I/O ----------

def _legacy_fields(title: str, text: str) -> tuple[list[str], str]:
    """Shorts collected before yt_video_meta existed only have `title | tags | description` text."""
    body = text[len(title) + 3:] if text.startswith(title) else text
    parts = [p.strip() for p in body.split(" | ")]
    return [p for p in parts[:-1] if p], parts[-1] if parts else ""


def load_shorts(since: date) -> pd.DataFrame:
    from .score import _read

    meta = _read("""select m.video_id, m.category, m.channel, m.published_date as date, m.title, m.tags,
                           m.hashtags, m.description, m.language, g.views_per_day,
                           'https://www.youtube.com/shorts/' || m.video_id as url
                    from stg_yt_video_meta m left join fct_youtube_view_growth g using (video_id)
                    where m.published_date >= ?""", [since])
    legacy = _read("""select substr(p.post_id, 4) as video_id, p.category, p.channel, p.post_date as date,
                             p.title, p.text, g.views_per_day, p.url
                      from stg_posts p left join fct_youtube_view_growth g on p.post_id = 'yt_' || g.video_id
                      where p.source = 'youtube' and p.post_date >= ?
                        and substr(p.post_id, 4) not in (select video_id from stg_yt_video_meta)""", [since])
    if not legacy.empty:
        split = [_legacy_fields(t, x) for t, x in zip(legacy["title"], legacy["text"], strict=True)]
        legacy["tags"] = [tags for tags, _ in split]
        legacy["description"] = [d for _, d in split]
        from ..ingest.youtube import clean_description, hashtags
        legacy["hashtags"] = [hashtags(t, x) for t, x in zip(legacy["title"], legacy["text"], strict=True)]
        legacy["description"] = legacy["description"].map(clean_description)
        legacy["language"] = None
        legacy = legacy.drop(columns="text")
    return pd.concat([d for d in (meta, legacy) if not d.empty] or [pd.DataFrame()], ignore_index=True)


def youtube_rising_terms() -> pd.DataFrame:
    cfg = settings()
    shorts = load_shorts(date.today() - timedelta(days=cfg["recent_days"] + cfg["baseline_days"] + 2))
    df = rising_terms(shorts, cfg=cfg)
    storage.write_mart("youtube_rising_terms", df)
    log.info("youtube_rising_terms: %d terms from %d Shorts", len(df), len(shorts))
    return df
