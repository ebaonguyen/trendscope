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
"""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

import pandas as pd

from ..config import ROOT, categories
from ..features import allowlist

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
    """Each Bluesky/YouTube search query, its words, and its #hashtag form."""
    out = set()
    for cfg in categories().values():
        for q in cfg.get("bluesky_queries", []) + cfg.get("youtube_queries", []):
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
