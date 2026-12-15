"""Text features: what counts as a 'term' in a post. Used by dbt (int_post_terms) and the ML step."""
from __future__ import annotations

import re
from itertools import pairwise

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

TOKEN = re.compile(r"[a-z0-9][a-z0-9'+&.-]*[a-z0-9+]|[a-z0-9]")

# Words that are common in post titles but never a trend on their own.
DOMAIN_STOP = {
    "anyone", "help", "new", "just", "like", "best", "question", "today", "know", "got",
    "need", "does", "did", "good", "really", "think", "make", "made", "first", "finally",
    "look", "looking", "want", "thoughts", "advice", "worth", "use", "using", "way",
    "day", "time", "year", "years", "people", "thing", "things", "guys", "lol", "pls",
    "please", "thanks", "vs", "hn", "show", "ask", "tell", "im", "i'm", "it's", "don't",
    "can't", "i've", "what's", "that's", "doesn't", "isn't", "didn't", "post", "rant",
    "update", "favorite", "found", "recommendations", "recommendation", "help!", "2025", "2026",
    # social / video boilerplate
    "shorts", "short", "ytshorts", "youtubeshorts", "fyp", "foryou", "foryoupage", "viral", "trending",
    "subscribe", "video", "videos", "youtube", "tiktok", "reels", "watch", "channel", "comment",
    "https", "http", "www", "com", "bsky", "social",
}
STOP = set(ENGLISH_STOP_WORDS) | DOMAIN_STOP


def tokenize(text: str) -> list[str]:
    toks = [t.strip(".'-") for t in TOKEN.findall(text.lower())]
    # Keep tokens with at least one letter, so version numbers like '6.3' aren't trends.
    # Skip domains/URLs (anything with a dot), they're link spam, not trends.
    return [t for t in toks if len(t) > 2 and t not in STOP and "." not in t and any(c.isalpha() for c in t)]


def extract_terms(text: str) -> set[str]:
    """Unigrams + adjacent bigrams of non-stopword tokens, once per document."""
    toks = tokenize(text)
    return set(toks) | {f"{a} {b}" for a, b in pairwise(toks) if a != b}
