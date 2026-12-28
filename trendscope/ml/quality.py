"""One shared cleaning step for every signal before scoring.

Applied to all categories and sources (Reddit, Bluesky, YouTube, HN, Wikipedia, Google Trends):

1. Warm-up        sources need 10 days of real data before they're scored
2. Blocklist      config/blocklist.txt: calendar words, everyday chatter, places, leagues
3. Search terms   Bluesky/YouTube posts are found by searching these words, so they can't
                  be trends for those sources (plurals and joined forms too: "plushies", "indiegames")
4. Common words   single everyday English words (wordfreq Zipf >= 4.0: "menu", "vintage", "week",
                  "play", "cake") are dropped from text sources; phrases like
                  "dubai chocolate" and rare words like "matcha" or "labubu" stay
5. Specificity    in multi-category text sources a term must be >= 2x more common in its
                  category than on average (drops generic words and off-topic keyword hits)
6. Support        a minimum number of distinct accounts (min_recent_docs) is applied later
                  in scoring.score_series

Phrases in config/phrases.txt (catchphrases like "in this town" or "6 7") skip filters 2-4,
since they're made of stopwords, numbers or everyday words on purpose. They still need to
pass the specificity and support checks.

After scoring, `flag_generic_terms` checks single dictionary words from single-category text sources
(Hacker News by default, `detection.generic_terms` in config) against the posts behind them: a word
used neither as a name nor about one story gets a `rejected_reason` and can't reach the leaderboard.
The rows stay in trend_scores (and the rejected_terms mart) so every rejection can be reviewed.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

from ..config import ROOT, categories
from ..features import STOP, allowlist, extract_terms

QUERY_SOURCES = {"bluesky", "youtube", "youtube_views"}
MIN_HISTORY_DAYS = 10
MIN_LIFT = 2.0
COMMON_ZIPF = 4.0  # Zipf 4 = 10 uses per million words; "matcha" is 2.7, "menu" 4.3, "week" 5.6


@lru_cache
def blocklist() -> frozenset[str]:
    path = ROOT / "config" / "blocklist.txt"
    if not path.exists():
        return frozenset()
    lines = (ln.split("#", 1)[0].strip().lower() for ln in path.read_text().splitlines())
    return frozenset(ln for ln in lines if ln)


def query_terms() -> set[str]:
    """Each YouTube search query, its words, and its #hashtag form."""
    out = set()
    for cfg in categories().values():
        for q in cfg.get("youtube_queries", []):
            q = q.lower()
            out.update({q, q.replace(" ", "")} | set(q.split()))
    return out


def _singular(word: str) -> str:
    if word.endswith(("xes", "ches", "shes", "sses")):
        return word[:-2]
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _query_forms(queries: frozenset[str]) -> tuple[frozenset[str], frozenset[str]]:
    return (frozenset(_singular(q) for q in queries), frozenset(_singular(q.replace(" ", "")) for q in queries))


def _searched(term: str, queries: set[str], forms: tuple | None = None) -> bool:
    """A search query in another form: plural ("plushies"), joined ("indiegames") or both.

    forms: _query_forms(queries), precomputed when checking many terms.
    """
    if _covered(term, queries):
        return True
    singular, joined = forms or _query_forms(frozenset(queries))
    return all(_singular(w) in singular for w in term.split()) or _singular(term.replace(" ", "")) in joined


def _covered(term: str, words: set[str] | frozenset[str]) -> bool:
    """True if the term is in the list, or every word of it is (e.g. 'christmas eve')."""
    return term in words or set(term.split()) <= words


@lru_cache(maxsize=200_000)
def is_common_word(term: str) -> bool:
    if " " in term:
        return False
    try:
        from wordfreq import zipf_frequency
    except ImportError:  # optional dependency; skip this filter if missing
        return False
    return zipf_frequency(term, "en") >= COMMON_ZIPF


def source_status(sig: pd.DataFrame) -> pd.DataFrame:
    """A day only counts if the source collected at least a quarter of its typical busy day."""
    cols = ["source", "first_date", "days_of_history", "status"]
    if sig.empty:
        return pd.DataFrame(columns=cols)
    vol = sig.assign(n=sig["docs"].fillna(1)).groupby(["source", "date"])["n"].sum().reset_index()
    rows = []
    for src, g in vol.groupby("source"):
        real = g[g["n"] >= 0.25 * g["n"].quantile(0.9)]
        days = int(real["date"].nunique())
        rows.append({"source": src, "first_date": real["date"].min(), "days_of_history": days,
                     "status": "active" if days >= MIN_HISTORY_DAYS else f"warming up ({days}/{MIN_HISTORY_DAYS} days)"})
    return pd.DataFrame(rows, columns=cols)


def category_specific(sig: pd.DataFrame, as_of: date, recent_days: int) -> pd.DataFrame:
    text = sig[sig["docs"].notna()]
    n_cats = text.groupby("source")["category"].nunique()
    multi = set(n_cats[n_cats >= 3].index)
    recent = text[text["source"].isin(multi) & (text["date"] > as_of - timedelta(days=recent_days))]
    if recent.empty:
        return sig
    cat = recent.groupby(["source", "category", "term"])["value"].sum().rename("cat").reset_index()
    total = cat.groupby(["source", "term"])["cat"].sum().rename("total").reset_index()
    lift = cat.merge(total, on=["source", "term"])
    lift["avg"] = lift["total"] / lift["source"].map(n_cats)
    specific = lift[lift["cat"] >= MIN_LIFT * lift["avg"]][["source", "category", "term"]]
    in_multi = sig["source"].isin(multi)
    return pd.concat([sig[~in_multi], sig[in_multi].merge(specific, on=["source", "category", "term"])],
                     ignore_index=True)


def clean_signals(sig: pd.DataFrame, as_of: date, recent_days: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (cleaned signals, source status)."""
    status = source_status(sig)
    sig = sig[sig["source"].isin(set(status.loc[status["status"] == "active", "source"]))]
    # Check each distinct term once, then mask every row of its history.
    terms, block, qt = sig["term"].unique(), blocklist(), query_terms()
    blocked = {t for t in terms if _covered(t, block)}
    forms = _query_forms(frozenset(qt))
    searched = {t for t in terms if _searched(t, qt, forms)}
    common = {t for t in terms if is_common_word(t)}
    term = sig["term"]
    noise = (term.isin(blocked) | (sig["source"].isin(QUERY_SOURCES) & term.isin(searched))
             | (sig["docs"].notna() & term.isin(common)))
    sig = sig[term.isin(allowlist()) | ~noise]
    return category_specific(sig, as_of, recent_days), status


# ---------- generic dictionary words (post-scoring, needs the posts) ----------

GENERIC_DEFAULTS = {"sources": ["hackernews"], "min_zipf": 3.5, "min_name_share": 0.6, "min_story_share": 0.6,
                    "min_observations": 3, "story_lift": 5.0, "phrases": False}
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'+&.-]*")


@lru_cache
def watchlist_terms() -> frozenset[str]:
    """Seed terms from config/sources.yaml (Google Trends, Wikipedia, GDELT lists): never rejected as generic."""
    out = set()
    for cfg in categories().values():
        for k in ("google_trends", "wikipedia", "gdelt"):
            out.update(str(t).replace("_", " ").lower() for t in cfg.get(k, []) or [])
    return frozenset(out)


def zipf(term: str) -> float:
    try:
        from wordfreq import zipf_frequency
    except ImportError:
        return 0.0
    return zipf_frequency(term, "en")


def _least_common(term: str) -> float:
    return min((zipf(w) for w in term.split()), default=0.0)


def _forms(term: str) -> set[str]:
    return {f for w in term.split() for f in (w, _singular(w), w + "s", w + "es")}


def name_share(texts: list[str], word: str) -> tuple[float, int]:
    """Share of the word's mentions written capitalized mid-title, in sentence-case titles only.

    Title Case headlines capitalize everything, so they're skipped; in "Muse is starting to roll out to
    Meta's smart glasses" a capital M is evidence of a name. Returns (share, observations).
    """
    forms, cap, n = _forms(word), 0, 0
    for text in texts:
        toks = _WORD.findall(text.split("\n", 1)[0])
        others = [w for w in toks[1:] if w.isalpha() and len(w) > 3 and w.lower() not in STOP
                  and w.lower().strip(".'-") not in forms]
        if not any(w[0].islower() for w in others):  # Title Case or too short to tell
            continue
        for w in toks[1:]:
            if w.lower().strip(".'-").removesuffix("'s") in forms:
                n += 1
                cap += not w[0].islower()
    return (cap / n if n else float("nan")), n


def story_share(texts: list[str], all_terms: Counter, n_all: int, word: str, lift: float) -> tuple[float, list[str]]:
    """Share of the word's posts that mention one of its top 3 co-terms: words seen in 2+ of its posts and
    `lift` x more common there than in all of the source's posts. High = one story ("anna's archive shuts
    down"), low = the word turns up in unrelated posts. Identical titles count once (syndicated copies)."""
    forms = _forms(word)
    uniq = list(dict.fromkeys(t.strip().lower() for t in texts))
    sets = [{x for x in extract_terms(t) if " " not in x and x not in forms} for t in uniq]
    co = Counter(x for st in sets for x in st)
    top = [x for x, c in co.most_common(40)
           if c >= 2 and n_all and (c / len(sets)) / max(all_terms[x] / n_all, 1e-9) >= lift][:3]
    share = float(np.mean([bool(st & set(top)) for st in sets])) if sets else 0.0
    return share, top


def flag_generic_terms(scores: pd.DataFrame, posts: pd.DataFrame | None, as_of: date, recent_days: int,
                       settings: dict | None) -> pd.DataFrame:
    """Add `rejected_reason` (+ generic_zipf, name_share, story_share, story_terms) to scores.

    A single-word term from a configured source is rejected when it is a dictionary word
    (Zipf >= min_zipf: "archive" 3.98; names like "skydive" 2.6 or "skibidi" 0 are never checked) and
    neither of two kinds of context says it's specific right now:
      * name:  capitalized mid-title in >= min_name_share of sentence-case mentions (>= min_observations)
      * story: >= min_story_share of its posts share a top co-term (see story_share); None switches this off,
        so only names count
    With `phrases`, a phrase made only of such words ("internet friends") is checked too: every word must be
    written as a name. phrases.txt and watchlist seed terms are exempt. No posts (or disabled) -> no rejections.
    """
    out = scores.assign(rejected_reason=pd.Series(pd.NA, index=scores.index, dtype=object))
    if not settings or not settings.get("enabled") or posts is None or posts.empty or scores.empty:
        return out
    cfg = {**GENERIC_DEFAULTS, **settings}
    mine = out["source"].isin(cfg["sources"]) & (cfg["phrases"] | ~out["term"].str.contains(" "))
    exempt = allowlist() | watchlist_terms()
    todo = out[mine & ~out["term"].isin(exempt)]
    todo = todo[todo["term"].map(_least_common) >= cfg["min_zipf"]]
    if todo.empty:
        return out
    recent = posts[posts["source"].isin(cfg["sources"]) & (posts["date"] <= as_of)
                   & (posts["date"] > as_of - timedelta(days=recent_days))]
    for src, rows in todo.groupby("source"):
        texts = recent.loc[recent["source"] == src, "text"].fillna("").tolist()
        term_sets = [extract_terms(t) for t in texts]
        all_terms = Counter(x for st in term_sets for x in st if " " not in x)
        for i, r in rows.iterrows():
            mine_texts = [t for t, st in zip(texts, term_sets, strict=True) if r["term"] in st]
            if not mine_texts:
                continue
            z = _least_common(r["term"])
            names, n_obs = min(name_share(mine_texts, w) for w in r["term"].split())
            story, top = story_share(mine_texts, all_terms, len(texts), r["term"], cfg["story_lift"])
            out.loc[i, ["generic_zipf", "name_share", "story_share"]] = [round(z, 2), names, round(story, 2)]
            out.at[i, "story_terms"] = ", ".join(top)
            is_name = n_obs >= cfg["min_observations"] and names >= cfg["min_name_share"]
            need_story = cfg["min_story_share"]  # None = being about one story isn't enough
            if is_name or (need_story is not None and story >= need_story):
                continue
            name_txt = (f"written as a name in {names:.0%} of {n_obs} sentence-case mentions"
                        if n_obs else "no sentence-case mentions to tell if it's a name")
            out.at[i, "rejected_reason"] = (
                f"generic word (Zipf {z:.1f} >= {cfg['min_zipf']}): {name_txt} (needs {cfg['min_name_share']:.0%}), "
                f"{story:.0%} of its posts share one story"
                + (f" ({', '.join(top)})" if top else "") + (f" (needs {need_story:.0%})" if need_story is not None else ""))
    return out


# ---------- terms only found in pasted tags (post-scoring, needs the posts) ----------

TAG_ONLY_DEFAULTS = {"sources": ["youtube", "youtube_views"], "min_title_share": 0.1}


def flag_tag_only_terms(scores: pd.DataFrame, posts: pd.DataFrame | None, as_of: date, recent_days: int,
                        settings: dict | None) -> pd.DataFrame:
    """Add `title_share` and set `rejected_reason` on YouTube terms almost no video says in its title.

    Shorts channels paste one block of popular tags under unrelated videos ("bhoot wala", "played sakura",
    "runner up's"), so its words rise together although no video is about them. The titles differ, so the
    copied-posts check can't see it. title_share = recent videos with the term in the title / recent videos with
    it anywhere; below min_title_share the term is a tag, not a topic. YouTube views reuse the same videos.
    phrases.txt and watchlist seed terms are exempt, an existing reason is kept.
    """
    if not settings or not settings.get("enabled") or posts is None or posts.empty or scores.empty:
        return scores
    cfg = {**TAG_ONLY_DEFAULTS, **settings}
    recent = posts[(posts["source"] == "youtube") & (posts["date"] <= as_of)
                   & (posts["date"] > as_of - timedelta(days=recent_days))]
    if recent.empty:
        return scores
    wanted = set(scores.loc[scores["source"].isin(cfg["sources"]), "term"])
    titled = Counter(t for x in recent["title"].fillna("") for t in extract_terms(x, phrases=True) & wanted)
    anywhere = Counter(t for x in recent["text"].fillna("") for t in extract_terms(x, phrases=True) & wanted)
    share = scores["term"].map(lambda t: titled[t] / anywhere[t] if anywhere[t] else np.nan)
    out = scores.assign(title_share=share.where(scores["source"].isin(cfg["sources"])))
    tag_only = ((out["title_share"] < cfg["min_title_share"]) & out["rejected_reason"].isna()
                & ~out["term"].isin(allowlist() | watchlist_terms()))
    out.loc[tag_only, "rejected_reason"] = [
        f"only in tags: {s:.0%} of the videos that mention it say it in the title (needs {cfg['min_title_share']:.0%})"
        for s in out.loc[tag_only, "title_share"]]
    return out


# ---------- copied posts (post-scoring) ----------

COPIED_DEFAULTS = {"sources": ["bluesky", "youtube", "youtube_views"], "min_text_share": 0.5}


def flag_copied_posts(scores: pd.DataFrame, settings: dict | None) -> pd.DataFrame:
    """Set `rejected_reason` on terms whose recent mentions are mostly copies of the same few texts.

    The score, the support bar and G2 all treat each account as an independent observation. 38 accounts pasting
    "how pinterest sees me: ..." are one text spreading, so its words ("aesthetic plushie") look like 38
    separate people talking about plushies, from a baseline of zero, and score near 100.
    text_share = distinct texts / distinct accounts over the recent window (scoring.score_series); below
    min_text_share, most mentions are copies. Hacker News is left out by default: people resubmitting one
    article title is how interest in a story shows there. phrases.txt terms are exempt, and an existing reason
    is kept. Signals without a `texts` column (frozen baselines) are never flagged.
    """
    if not settings or not settings.get("enabled") or scores.empty or "text_share" not in scores:
        return scores
    cfg = {**COPIED_DEFAULTS, **settings}
    copied = (scores["source"].isin(cfg["sources"]) & (scores["text_share"] < cfg["min_text_share"])
              & ~scores["term"].isin(allowlist()) & scores["rejected_reason"].isna())
    out = scores.copy()
    out.loc[copied, "rejected_reason"] = [
        f"copied posts: {r.recent_docs:.0f} accounts but only {r.text_share:.0%} as many different texts "
        f"(needs {cfg['min_text_share']:.0%})" for r in out[copied].itertuples()]
    return out
