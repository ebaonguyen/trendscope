"""Meme candidates: phrases spreading across accounts and categories, with a reason for every rejection.

The leaderboard scores each source|category|term on its own and rejects text that is mostly copied. Memes break
both assumptions: one phrase turns up in several categories, and copying is how a format spreads. This step reads
the same posts (stg_posts), counts differently, and writes its own marts. It never changes the leaderboard,
trend_scores or any `detection` setting.

  1. phrases    2-4 word phrases, joined hashtags and rare single words, once per account, pooled over categories
  2. rising     Dunning G2 of accounts now vs the baseline, on posts of one source
  3. topics     phrases used by the same accounts are one topic ("boom clap", "boomclap", "clap trend")
  4. gates      each topic is a `candidate`, `confirmed` (2+ sources pass) or `rejected` with its reasons

Settings: `meme_candidates` in config/sources.yaml. Method, limits and evaluation: docs/meme-candidates.md.

    python -m trendscope.ml.memes [--as-of 2026-12-21] [--no-write]
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, timedelta

import pandas as pd
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from ..config import load_config
from ..features import SEGMENT, STOP, allowlist, copy_key, raw_tokens
from . import quality
from .scoring import signed_g2

DEFAULTS = {
    "sources": ["bluesky", "youtube", "reddit"], "recent_days": 3, "baseline_days": 28, "min_baseline_days": 5,
    "min_accounts": 8, "min_g2": 10.83, "near_miss_g2": 6.63, "min_versions": 5, "min_active_days": 2, "max_day_share": 0.8,
    "min_categories": 3, "topic_overlap": 0.8, "rare_word_zipf": 2.5, "max_rejected": 100,
    "seasonal_words": [],
}
NESTED_SHARE = 0.9  # a phrase whose accounts nearly all used a longer phrase around it is only a piece of it
TAG_NOISE = ("viral", "shorts", "short", "trending", "foryou", "fyp", "youtube", "tiktok", "subscribe", "explore")
FULL_BASELINE_DAYS = 14  # under this, a rise is measured against too little history to be sure of

COLS = ["as_of", "topic", "status", "reason", "failed", "confidence", "notes", "sources", "source", "accounts",
        "accounts_before", "growth", "g2", "versions", "copied_share", "categories", "active_days", "max_day_share",
        "baseline_days", "phrases", "examples", "example_urls"]
HISTORY_COLS = ["as_of", "topic", "status", "reason", "source", "accounts", "versions", "growth", "g2"]


def settings() -> dict:
    return {**DEFAULTS, **(load_config().get("meme_candidates") or {})}


# ---------- phrases ----------

def _word_ok(w: str) -> bool:
    return w.isascii() and "." not in w and "&" not in w and w not in {"http", "https", "www"}


def phrases(text: str, rare_zipf: float = 2.5) -> dict[str, str]:
    """{key: phrase} for one post. The key has no spaces, so "#boomclap" and "boom clap" are the same phrase."""
    out: dict[str, str] = {}

    def add(phrase: str) -> None:
        key = phrase.replace(" ", "")
        if " " in phrase or key not in out:  # keep the readable spelling
            out[key] = phrase

    allow = allowlist()
    for seg in SEGMENT.split(text or ""):
        toks = raw_tokens(seg)
        for n in (2, 3, 4):
            for i in range(len(toks) - n + 1):
                w = toks[i:i + n]
                phrase = " ".join(w)
                if phrase in allow:
                    add(phrase)
                elif (w[0] not in ENGLISH_STOP_WORDS and w[-1] not in ENGLISH_STOP_WORDS and len(set(w)) > 1
                      and all(map(_word_ok, w)) and any(x not in STOP and len(x) > 2 and x.isalpha() for x in w)):
                    add(phrase)
        for w in toks:  # coined words ("huss") and joined hashtags ("boomclap") aren't in the dictionary
            if len(w) > 3 and w.isalpha() and _word_ok(w) and w not in STOP and quality.zipf(w) < rare_zipf:
                add(w)
    return out


def _mentions(posts: pd.DataFrame, rare_zipf: float) -> tuple[pd.DataFrame, dict[str, str]]:
    """One row per post and phrase, plus each key's most used spelling."""
    keys, spelled = [], defaultdict(lambda: defaultdict(int))
    for text in posts["text"]:
        found = phrases(text, rare_zipf)
        keys.append(list(found))
        for k, p in found.items():
            spelled[k][p] += 1
    long = posts.assign(key=keys)[["post_id", "date", "category", "author", "copy", "key"]]
    long = long.explode("key").dropna(subset=["key"])
    # a spelling with spaces reads better than the joined hashtag, however common the hashtag is
    return long, {k: max(v, key=lambda p: (" " in p, v[p], p)) for k, v in spelled.items()}


# ---------- one source ----------

def rising(posts: pd.DataFrame, as_of: date, cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str]]:
    """Phrases with enough accounts in one source, measured now vs before. Returns (stats, recent mentions, names).

    accounts          distinct accounts in the recent window, over all categories
    versions          accounts outside the most copied text, plus one: 40 accounts pasting one text = 1 version
    max_day_share     share of the accounts that posted on the busiest single day
    """
    none = pd.DataFrame(), pd.DataFrame(), {}
    start = as_of - timedelta(days=cfg["recent_days"] - 1)
    posts = posts[(posts["date"] <= as_of) & (posts["date"] >= start - timedelta(days=cfg["baseline_days"]))]
    if posts.empty:
        return none
    # Days with under a quarter of the usual posts are stragglers from before collection began, not history.
    per_day = posts.groupby("date").size()
    posts = posts[posts["date"].isin(per_day[per_day >= 0.25 * per_day.quantile(0.9)].index)]
    is_now = posts["date"] >= start
    base_days = posts.loc[~is_now, "date"].nunique()
    if not is_now.any() or base_days < cfg["min_baseline_days"]:
        return none
    long, names = _mentions(posts, cfg["rare_word_zipf"])
    now, before = long[long["date"] >= start], long[long["date"] < start]
    stats = now.groupby("key").agg(accounts=("author", "nunique"), active_days=("date", "nunique"))
    keep = stats["accounts"] >= cfg["min_accounts"]
    stats, now, before = stats[keep], now[now["key"].isin(stats.index[keep])], before[before["key"].isin(stats.index[keep])]
    if stats.empty:
        return none
    top_text = now.groupby(["key", "copy"])["author"].nunique().groupby("key").max()
    top_day = now.groupby(["key", "date"])["author"].nunique().groupby("key").max()
    # Account-days on both sides, so an account posting daily counts the same way now and before.
    day_accounts = posts.groupby("date")["author"].nunique()
    n1, n0 = day_accounts[day_accounts.index >= start].sum(), day_accounts[day_accounts.index < start].sum()

    def account_days(df):
        return df.drop_duplicates(["key", "date", "author"]).groupby("key").size().reindex(stats.index).fillna(0)
    k1, k0 = account_days(now), account_days(before)
    stats = stats.assign(
        versions=stats["accounts"] - top_text + 1,
        copied_share=(top_text / stats["accounts"]).round(2),
        max_day_share=(top_day / stats["accounts"]).round(2),
        accounts_before=before.groupby("key")["author"].nunique().reindex(stats.index).fillna(0).astype(int),
        growth=((k1 / n1) / ((k0 + 0.5) / n0)).round(2),
        g2=signed_g2(k1, n1, k0, n0).round(1),
        categories=now.groupby("key")["category"].agg(lambda c: sorted(set(c))),
        baseline_days=base_days,
    )
    return stats, now, names


def group_topics(stats: pd.DataFrame, now: pd.DataFrame, overlap: float) -> dict[str, list[str]]:
    """{lead key: [keys]}: a phrase joins the first stronger one that `overlap` of its accounts also used.

    Strongest = most categories (so a narrow piece can't hide a phrase that spread), then most independent
    versions, most accounts and the shortest wording.
    """
    who = now.groupby("key")["author"].agg(set)
    order = (stats.reset_index(names="key").assign(size=lambda d: d["key"].str.len(), breadth=lambda d: d["categories"].str.len())
             .sort_values(["breadth", "versions", "accounts", "size", "key"],
                          ascending=[False, False, False, True, True])["key"])
    topics: dict[str, list[str]] = {}
    for k in order:
        lead = next((t for t in topics if len(who[k] & who[t]) >= overlap * len(who[k])), None)
        topics.setdefault(lead or k, []).append(k)
    return topics


# ---------- gates ----------

def word_problem(phrase: str, seasonal: frozenset[str]) -> tuple[str, str] | None:
    """(code, explanation) when the wording alone rules a phrase out. config/phrases.txt terms are exempt."""
    if phrase in allowlist():
        return None
    queries = quality.query_terms()
    if quality._searched(phrase, queries, quality._query_forms(frozenset(queries))):
        return "search_artifact", "it's one of our own search phrases, so finding it proves nothing"
    words, block = phrase.split(), quality.blocklist()
    if hit := seasonal & set(words):
        return "seasonal", f"calendar phrase ({', '.join(sorted(hit))}) that rises every year"
    listed = {b for b in block if f" {b} " in f" {phrase} "}
    rest = f" {phrase} "
    for b in sorted(listed, key=len, reverse=True):
        rest = rest.replace(f" {b} ", "  ")
    left = [w for w in rest.split() if w not in STOP]
    common = all(quality.zipf(w) >= quality.COMMON_ZIPF for w in left)
    # "social media", "official trailer", "gaming shorts": one or two everyday words name nothing in particular.
    # Three or more ("losing our baby faces") are a wording people chose to repeat, so they stay.
    if not left or (common and (listed or len(left) < 3)):
        return "everyday", "everyday words or a place name, not a specific phrase"
    if len(words) == 1 and phrase.startswith(TAG_NOISE):
        return "everyday", "a hashtag people add to any video"
    return None


def drop_nested(stats: pd.DataFrame, now: pd.DataFrame, names: dict[str, str]) -> pd.DataFrame:
    """Drop a phrase nearly always written inside a longer one: "york city" when it's "new york city"."""
    who = now.groupby("key")["author"].agg(set)
    by_word = defaultdict(list)
    for k in stats.index:
        for w in set(names[k].split()):
            by_word[w].append(k)
    nested = []
    for k in stats.index:
        inside = f" {names[k]} "
        longer = (j for j in by_word[names[k].split()[0]] if j != k and inside in f" {names[j]} ")
        if any(len(who[k] & who[j]) >= NESTED_SHARE * len(who[k]) for j in longer):
            nested.append(k)
    return stats.drop(index=nested)


def failures(phrase: str, r: pd.Series, cfg: dict) -> list[tuple[str, str]]:
    """Every gate a topic fails, most basic first, as (code, explanation). Empty = it passes."""
    out = []
    if p := word_problem(phrase, frozenset(cfg["seasonal_words"])):
        out.append(p)
    if r["g2"] < cfg["min_g2"]:
        out.append(("not_rising", f"no clear rise: {r['accounts']} accounts now, G2 {r['g2']:.1f} (needs {cfg['min_g2']}), "
                                  f"{r['baseline_days']} days of history"))
    if r["versions"] < cfg["min_versions"]:
        out.append(("copied", f"{r['accounts']} accounts but only {r['versions']} independent version(s) "
                              f"(needs {cfg['min_versions']})"))
    if r["active_days"] < cfg["min_active_days"] or r["max_day_share"] > cfg["max_day_share"]:
        out.append(("one_day_burst", f"{r['max_day_share']:.0%} of its accounts posted on one day "
                                     f"(allowed: {cfg['max_day_share']:.0%})"))
    if len(r["categories"]) < cfg["min_categories"]:
        out.append(("narrow", f"only in {len(r['categories'])} of our search categories (needs {cfg['min_categories']}): "
                              "a niche topic, an advert or one release, not something spreading"))
    return out


def _examples(posts: pd.DataFrame, now: pd.DataFrame, key: str, n: int = 3) -> tuple[list[str], list[str]]:
    """The most popular post of each of the topic's top texts, so copies don't fill the list."""
    p = posts[posts["post_id"].isin(set(now.loc[now["key"] == key, "post_id"]))]
    p = p.sort_values(["score", "post_id"], ascending=[False, True]).drop_duplicates("copy").head(n)
    return [" ".join(str(t).split())[:140] for t in p["title"]], p["url"].fillna("").tolist()


def _wordings(found: list[str], n: int = 8) -> list[str]:
    """A topic's phrases, those that add new words first, so twelve slices of one title don't hide the rest."""
    seen, fresh, rest = set(), [], []
    for p in found:
        words = {w for w in p.split() if w not in STOP}
        (rest if words & seen else fresh).append(p)
        seen |= words
    return (fresh + rest)[:n]


def _source_topics(posts: pd.DataFrame, source: str, as_of: date, cfg: dict) -> list[dict]:
    stats, now, names = rising(posts, as_of, cfg)
    if stats.empty:
        return []
    tracked = {p.replace(" ", "") for p in allowlist()}
    near = drop_nested(stats[stats["g2"] >= cfg["near_miss_g2"]], now, names)
    near = near[near["g2"] < cfg["min_g2"]]
    stats = stats[(stats["g2"] >= cfg["min_g2"]) | stats.index.isin(tracked)]  # tracked phrases: say why they're absent
    stats = drop_nested(stats, now, names)
    # Boilerplate is grouped apart: otherwise "gaming shorts" would lead, and hide, the meme in the same videos.
    seasonal = frozenset(cfg["seasonal_words"])
    noise = stats.index.map(lambda k: word_problem(names[k], seasonal) is not None).to_numpy(bool)
    topics = {**group_topics(stats[~noise], now, cfg["topic_overlap"]),
              **group_topics(stats[noise], now, cfg["topic_overlap"])}
    # Near misses fail only the rise test. Grouped apart too, so listing them can't change what passes.
    near = near.loc[[k for k, r in near.iterrows() if k not in stats.index
                     and [code for code, _ in failures(names[k], r, cfg)] == ["not_rising"]]]
    topics.update(group_topics(near, now, cfg["topic_overlap"]))
    stats = pd.concat([stats, near])
    rows = []
    for lead, keys in topics.items():
        r = stats.loc[lead]
        titles, urls = _examples(posts, now, lead)
        rows.append({**r.to_dict(), "topic": names[lead], "source": source, "keys": set(keys),
                     "fails": failures(names[lead], r, cfg), "phrases": _wordings([names[k] for k in keys]),
                     "examples": titles, "example_urls": urls})
    return rows


def _confidence(r: dict, n_passing: int) -> tuple[str, list[str]]:
    notes = []
    if r["baseline_days"] < FULL_BASELINE_DAYS:
        notes.append(f"short baseline ({r['baseline_days']} days)")
    if r["copied_share"] > 0.5:
        notes.append(f"{r['copied_share']:.0%} of its accounts used the same text")
    if n_passing < 2:
        notes.append("seen rising on one platform only")
    else:
        notes.append(f"rising independently on {n_passing} platforms")
    weak = r["baseline_days"] < FULL_BASELINE_DAYS or r["copied_share"] > 0.5
    return ("low" if weak else "high" if n_passing >= 2 else "medium"), notes


def find(posts: pd.DataFrame, as_of: date, cfg: dict | None = None) -> pd.DataFrame:
    """Meme topics as of a day, passing and rejected. Pure: reads only posts dated <= as_of, writes nothing.

    posts: post_id, date, source, category, author, title, text, score, url (score.load_posts shape + category, author).
    """
    cfg = {**DEFAULTS, **(cfg or {})}
    if posts.empty:
        return pd.DataFrame(columns=COLS)
    posts = posts.assign(author=posts["author"].fillna(posts["post_id"]), copy=posts["text"].map(copy_key))
    rows = [r for s in cfg["sources"] for r in _source_topics(posts[posts["source"] == s], s, as_of, cfg)]
    # The same topic on two sources (their phrase sets share a lead) becomes one row, best evidence first.
    rows.sort(key=lambda r: (bool(r["fails"]), -r["g2"], r["topic"]))
    merged: list[list[dict]] = []
    for r in rows:
        lead = r["topic"].replace(" ", "")
        same = next((m for m in merged if all(x["source"] != r["source"] for x in m)
                     and (lead in m[0]["keys"] or m[0]["topic"].replace(" ", "") in r["keys"])), None)
        same.append(r) if same else merged.append([r])
    out = []
    for group in merged:
        r, passing = group[0], [x for x in group if not x["fails"]]
        confidence, notes = _confidence(r, len(passing)) if passing else (None, [])
        out.append({**r, "as_of": as_of, "sources": [x["source"] for x in group],
                    "status": "confirmed" if len(passing) >= 2 else "candidate" if passing else "rejected",
                    "failed": [c for c, _ in r["fails"]], "reason": "; ".join(t for _, t in r["fails"]) or None,
                    "confidence": confidence, "notes": notes})
    df = pd.DataFrame(out, columns=COLS)
    if df.empty:
        return df
    df = df.sort_values(["status", "g2"], key=lambda s: s.map({"confirmed": 0, "candidate": 1, "rejected": 2})
                        if s.name == "status" else -s, kind="stable")
    rejected = df["status"] == "rejected"
    return pd.concat([df[~rejected], df[rejected].head(cfg["max_rejected"])], ignore_index=True)


# ---------- run ----------

def load_posts(as_of: date, cfg: dict) -> pd.DataFrame:
    from .score import _read

    since = as_of - timedelta(days=cfg["recent_days"] + cfg["baseline_days"])
    df = _read("""select post_id, post_date as date, source, category, author, title, text, score, url from stg_posts
                  where post_date between ? and ? and list_contains(?, source)""", [since, as_of, list(cfg["sources"])])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def write(df: pd.DataFrame, as_of: date) -> None:
    """Today's topics (meme_candidates) and one compact row per topic and day (meme_candidates_history)."""
    from .. import storage

    storage.write_mart("meme_candidates", df)
    path = storage.MARTS_DIR / "meme_candidates_history.parquet"
    hist = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=HISTORY_COLS)
    hist = hist[pd.to_datetime(hist["as_of"]).dt.date != as_of]
    parts = [d for d in (hist, df[HISTORY_COLS]) if not d.empty]
    storage.write_mart("meme_candidates_history", pd.concat(parts, ignore_index=True) if parts else hist)


def run(as_of: date | None = None, save: bool = True) -> pd.DataFrame:
    from .score import default_as_of

    as_of, cfg = as_of or default_as_of(), settings()
    df = find(load_posts(as_of, cfg), as_of, cfg)
    if save:
        write(df, as_of)
    return df


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Meme candidates, with a reason for every rejection.")
    ap.add_argument("--as-of", type=date.fromisoformat, default=None)
    ap.add_argument("--no-write", action="store_true", help="print the list, write no marts")
    a = ap.parse_args(argv)
    df = run(a.as_of, save=not a.no_write)
    print(df["status"].value_counts().to_string() if len(df) else "no topics")
    for r in df.itertuples():
        print(f"{r.status:<10} {r.topic:<28} {r.source:<8} {r.accounts:>4} accounts  {r.reason if r.status == 'rejected' else '; '.join(r.notes)}")
        if len(r.phrases) > 1:
            print(f"{'':<11}also: {', '.join(r.phrases[1:])}")


if __name__ == "__main__":
    main()
