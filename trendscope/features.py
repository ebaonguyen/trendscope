"""Text features: what counts as a 'term' in a post. Used by dbt (int_post_terms) and the ML step.

Every post gives unigrams + bigrams of its non-stopword tokens. Two extras catch catchphrases
and video formats ("in this town", "6 7"), which are mostly stopwords or numbers:

* allowlist   phrases in config/phrases.txt are always kept as terms when a post contains them
* phrase mode for categories with `phrases: true` in config/sources.yaml, 3-4 word n-grams
              (stopwords included) and short "quoted phrases" become terms too
"""
from __future__ import annotations

import re
from functools import lru_cache
from itertools import pairwise

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from .config import ROOT, categories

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


def raw_tokens(text: str) -> list[str]:
    """Every token, stopwords and numbers included (for phrases like "in this town" or "6 7")."""
    return [t for t in (t.strip(".'-") for t in TOKEN.findall(text.lower())) if t]


# Phrases never span these: tag lists ("a | b"), hashtags, punctuation, quotes, " - ".
SEGMENT = re.compile(r"[|#\n,;:!?()\[\]/\"“”…]+|\s-\s")
QUOTED = re.compile(r"[\"“]([^\"“”]{3,80})[\"”]")
NGRAM_SIZES = (3, 4)
MAX_QUOTED_WORDS = 6


def _phrase_ok(words: list[str]) -> bool:
    """At least one real word (not a stopword, has a letter, 3+ chars), and no links."""
    return (any(w not in STOP and len(w) > 2 and any(c.isalpha() for c in w) for w in words)
            and not any(w in {"https", "http", "www"} or "." in w for w in words))


def ngram_phrases(text: str) -> set[str]:
    out = set()
    for seg in SEGMENT.split(text):
        toks = raw_tokens(seg)
        for n in NGRAM_SIZES:
            for i in range(len(toks) - n + 1):
                words = toks[i:i + n]
                if len(set(words)) > 1 and _phrase_ok(words):
                    out.add(" ".join(words))
    return out


def quoted_phrases(text: str) -> set[str]:
    out = set()
    for q in QUOTED.findall(text):
        words = raw_tokens(q)
        if 2 <= len(words) <= MAX_QUOTED_WORDS and _phrase_ok(words):
            out.add(" ".join(words))
    return out


@lru_cache
def allowlist() -> frozenset[str]:
    """config/phrases.txt: catchphrases to keep even though they're stopwords, numbers or common words."""
    path = ROOT / "config" / "phrases.txt"
    if not path.exists():
        return frozenset()
    lines = (ln.split("#", 1)[0] for ln in path.read_text().splitlines())
    return frozenset(p for p in (" ".join(raw_tokens(ln)) for ln in lines) if p)


@lru_cache
def phrase_categories() -> frozenset[str]:
    """Categories with `phrases: true` in config/sources.yaml."""
    return frozenset(c for c, cfg in categories().items() if cfg.get("phrases"))


def allowlisted_phrases(text: str) -> set[str]:
    allow = allowlist()
    if not allow:
        return set()
    padded = f" {' '.join(raw_tokens(text))} "
    return {p for p in allow if f" {p} " in padded}


def extract_terms(text: str, phrases: bool = False) -> set[str]:
    """Unigrams + adjacent bigrams of non-stopword tokens, once per document.

    Allowlisted phrases are always added. With phrases=True, 3-4 word n-grams and
    quoted phrases are added as well.
    """
    toks = tokenize(text)
    out = set(toks) | {f"{a} {b}" for a, b in pairwise(toks) if a != b} | allowlisted_phrases(text)
    if phrases:
        out |= ngram_phrases(text) | quoted_phrases(text)
    return out


# ---------- Chain posts ----------
# "If you see this, drop a plushie 🧸" copied by dozens of accounts is an internet meme, not
# demand for plushies. A post's first line, minus punctuation and emoji, is its template; a
# template posted by CHAIN_MIN_AUTHORS+ different accounts is a chain post. Only social sources
# (on HN, many people submit the same article title, which isn't a chain).
CHAIN_SOURCES = {"bluesky"}
CHAIN_MIN_AUTHORS = 5
CHAIN_MIN_WORDS = 4      # shorter first lines ("my plushie!") collide by accident
CHAIN_KEY_WORDS = 6      # last words of the first line: "If you see this..." / "you see this..." match
CHAIN_CATEGORY = "memes_internet"


def chain_key(text: str) -> str | None:
    first = re.split(r"\n| \| ", text or "", maxsplit=1)[0]
    toks = raw_tokens(first)
    return " ".join(toks[-CHAIN_KEY_WORDS:]) if len(toks) >= CHAIN_MIN_WORDS else None


COPY_KEY_WORDS = 12


def copy_key(text: str) -> str:
    """What makes two posts "the same text": the first 12 words of the first line, ignoring case, punctuation
    and emoji. A first line under CHAIN_MIN_WORDS words ("good morning!") is too short to tell, so the whole
    text is used. Posts with equal keys count as one text (`texts` in int_term_daily)."""
    first = raw_tokens(re.split(r"\n| \| ", text or "", maxsplit=1)[0])
    toks = first if len(first) >= CHAIN_MIN_WORDS else raw_tokens(text or "")
    return " ".join(toks[:COPY_KEY_WORDS])


def chain_posts(posts):
    """Boolean Series over posts (needs source, text, author or post_id): True for chain posts."""
    import pandas as pd

    key = pd.Series([chain_key(t) for t in posts["text"]], index=posts.index)
    who = posts["author"].fillna(posts["post_id"]) if "author" in posts else posts["post_id"]
    social = posts["source"].isin(CHAIN_SOURCES) & key.notna()
    df = pd.DataFrame({"source": posts["source"], "key": key, "who": who})[social]
    authors = df.groupby(["source", "key"])["who"].transform("nunique")
    return pd.Series(False, index=posts.index) | (authors >= CHAIN_MIN_AUTHORS).reindex(posts.index, fill_value=False)
