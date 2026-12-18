"""Evidence dossier for one term, from the warehouse and committed files only (read-only, no network).

    python -m trendscope.evidence "crybaby pop mart"
    python -m trendscope.evidence labubu --days 60 --json

Shows what the data says, so explanations and audits start from facts:
  series       daily value (and distinct authors for post sources) per source/category, last --days days
  shape        first non-zero day, peak day, share of the recent 3 days carried by the biggest day (spike),
               and the max before the 28-day baseline vs the recent mean (resurgence check)
  authors      post sources: top authors' share of recent mentions, and the share of recent mentions whose
               title is repeated word for word by 3+ accounts (chain posts, copy-paste spam)
  posts        a few recent example posts (title, source, url)
  board        days on the leaderboard and the hand label from data/review/leaderboard_review.csv
Spelling variants are matched with scoring.term_key ("labubus", "#labubu").
"""
from __future__ import annotations

import argparse
import json
from datetime import timedelta

import duckdb
import pandas as pd

from . import review
from .config import MARTS_DIR, WAREHOUSE
from .ml.scoring import term_key


def _con():
    return duckdb.connect(str(WAREHOUSE), read_only=True)


def gather(term: str, days: int = 45) -> dict:
    key = term_key(term.lower())
    with _con() as con:
        terms = [t for (t,) in con.execute("select distinct term from fct_term_signals").fetchall()
                 if term_key(t) == key]
        if not terms:
            return {"term": term, "found": False}
        sig = con.execute("select signal_date as date, source, category, term, value, docs from fct_term_signals "
                          "where term in (select unnest(?::varchar[]))", [terms]).df()
        sig["date"] = pd.to_datetime(sig["date"]).dt.date
        last = sig["date"].max()
        recent_start = last - timedelta(days=2)
        posts = con.execute("""
            select p.post_id, p.source, p.author, p.post_date, p.title, p.url
            from int_post_terms t join stg_posts p using (post_id)
            where t.term in (select unnest(?::varchar[])) and t.post_date >= ?""", [terms, recent_start]).df()
        if not posts.empty:  # all titles by every author in the window, to find copy-paste
            dup = con.execute("""
                select lower(trim(title)) as t, count(distinct coalesce(author, post_id)) as n
                from stg_posts where post_date >= ? and title <> '' group by 1 having n >= 3""",
                              [recent_start]).df()
            repeated = set(dup["t"])
    series = []
    for (src, cat), g in sig.groupby(["source", "category"]):
        s = g.groupby("date")[["value", "docs"]].sum(min_count=1).sort_index()
        window = s[s.index >= recent_start]["value"]
        base = s[(s.index < recent_start) & (s.index >= recent_start - timedelta(days=28))]["value"]
        older = s[s.index < recent_start - timedelta(days=28)]["value"]
        nz = s[s["value"] > 0]
        series.append({
            "source": src, "category": cat,
            "first_nonzero": str(nz.index.min()) if len(nz) else None,
            "peak_day": str(s["value"].idxmax()), "peak": round(float(s["value"].max()), 2),
            "recent_mean": round(float(window.mean()), 2) if len(window) else 0.0,
            "baseline_mean": round(float(base.mean()), 2) if len(base) else None,
            "spike_share": round(float(window.max() / window.sum()), 2) if window.sum() > 0 else None,
            "max_before_baseline": round(float(older.max()), 2) if len(older) else None,
            "daily": {str(d): (round(float(r.value), 2), None if pd.isna(r.docs) else int(r.docs))
                      for d, r in s[s.index > last - timedelta(days=days)].iterrows()},
        })
    out = {"term": term, "found": True, "matched_terms": terms, "as_of": str(last), "series": series}
    if not posts.empty:
        by_author = posts.groupby(posts["author"].fillna(posts["post_id"]))["post_id"].nunique()
        out["authors"] = {"recent_posts": int(posts["post_id"].nunique()), "distinct_authors": int(len(by_author)),
                          "top3_share": round(float(by_author.nlargest(3).sum() / by_author.sum()), 2),
                          "copy_paste_share": round(float(posts["title"].str.lower().str.strip().isin(repeated).mean()), 2)}
        out["posts"] = posts.drop_duplicates("title").head(6)[["post_date", "source", "title", "url"]].astype(str) \
            .to_dict("records")
    hist = MARTS_DIR / "leaderboard_history.parquet"
    if hist.exists():
        h = pd.read_parquet(hist)
        h = h[h["term"].map(lambda t: term_key(str(t)) == key)]
        out["board_days"] = sorted(str(d) for d in h["as_of"].unique())
    labels = review.load()
    hit = labels[labels["term"].map(lambda t: term_key(str(t)) == key)]
    out["label"] = hit[["term", "verdict", "note", "first_seen"]].to_dict("records")
    return out


def _print(d: dict) -> None:
    if not d["found"]:
        print(f"{d['term']}: not in fct_term_signals (check spelling, or it's filtered before dbt)")
        return
    print(f"{d['term']}  (matched {d['matched_terms']}, data through {d['as_of']})")
    for s in d["series"]:
        print(f"- {s['source']}/{s['category']}: first {s['first_nonzero']}, peak {s['peak']} on {s['peak_day']}, "
              f"recent {s['recent_mean']} vs baseline {s['baseline_mean']}, spike share {s['spike_share']}, "
              f"max before baseline {s['max_before_baseline']}")
        tail = list(s["daily"].items())[-10:]
        print("    " + "  ".join(f"{k[5:]}:{v[0]}" + (f"/{v[1]}" if v[1] is not None else "") for k, v in tail))
    if a := d.get("authors"):
        print(f"authors (last 3 days): {a['recent_posts']} posts by {a['distinct_authors']} accounts, top 3 = "
              f"{a['top3_share']:.0%}, copy-paste titles = {a['copy_paste_share']:.0%}")
    for p in d.get("posts", []):
        print(f"  {p['post_date']} {p['source']}: {p['title'][:100]}  {p['url']}")
    print(f"board days: {d.get('board_days') or 'none'}; label: {d.get('label') or 'unlabelled'}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Evidence dossier for a term (read-only).")
    p.add_argument("term")
    p.add_argument("--days", type=int, default=45)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    d = gather(a.term, a.days)
    print(json.dumps(d, indent=1, default=str)) if a.json else _print(d)


if __name__ == "__main__":
    main()
