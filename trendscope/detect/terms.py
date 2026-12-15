"""Turn post titles into daily term counts (the 'discovery' signal)."""
from __future__ import annotations

import re

import pandas as pd
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

TOKEN = re.compile(r"[a-z0-9][a-z0-9'+&.-]*[a-z0-9+]|[a-z0-9]")

# Words that are common in post titles but never a trend on their own.
DOMAIN_STOP = {
    "anyone", "help", "new", "just", "like", "best", "question", "today", "know", "got",
    "need", "does", "did", "good", "really", "think", "make", "made", "first", "finally",
    "look", "looking", "want", "thoughts", "advice", "worth", "got", "use", "using", "way",
    "day", "time", "year", "years", "people", "thing", "things", "guys", "lol", "pls",
    "please", "thanks", "vs", "hn", "show", "ask", "tell", "im", "i'm", "it's", "don't",
    "can't", "i've", "what's", "that's", "doesn't", "isn't", "didn't", "post", "rant",
    "update", "favorite", "found", "recommendations", "recommendation", "help!", "2025", "2026",
}
STOP = set(ENGLISH_STOP_WORDS) | DOMAIN_STOP


def tokenize(text: str) -> list[str]:
    toks = [t.strip(".'-") for t in TOKEN.findall(text.lower())]
    return [t for t in toks if len(t) > 2 and t not in STOP and not t.isdigit()]


def extract_terms(text: str) -> set[str]:
    """Unigrams + adjacent bigrams of non-stopword tokens, once per document."""
    toks = tokenize(text)
    return set(toks) | {f"{a} {b}" for a, b in zip(toks, toks[1:]) if a != b}


def load_posts(df: pd.DataFrame) -> pd.DataFrame:
    """De-duplicate posts collected across runs and attach a UTC day."""
    if df.empty:
        return df
    df = df.sort_values("score").drop_duplicates("id", keep="last").copy()
    df["date"] = pd.to_datetime(df["created_at"], utc=True).dt.date
    df["text"] = df["title"].fillna("") + " " + df["body"].fillna("").str[:200]
    return df


def term_daily(posts: pd.DataFrame) -> pd.DataFrame:
    """date, source, category, term, docs, engagement, total_docs, value (docs per 1k posts)."""
    if posts.empty:
        return pd.DataFrame()
    exploded = posts.assign(term=posts["text"].map(lambda t: sorted(extract_terms(t)))).explode("term")
    exploded = exploded.dropna(subset=["term"])
    keys = ["date", "source", "category"]
    counts = (exploded.groupby(keys + ["term"])
              .agg(docs=("id", "nunique"), engagement=("score", "sum"))
              .reset_index())
    totals = posts.groupby(keys)["id"].nunique().rename("total_docs").reset_index()
    out = counts.merge(totals, on=keys)
    # Normalize by volume so a busy day doesn't look like a trend for every word.
    out["value"] = out["docs"] / out["total_docs"] * 1000
    return out
