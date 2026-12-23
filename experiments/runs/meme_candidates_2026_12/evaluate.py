"""Replay meme candidates day by day with only the posts each day's run had collected.

    python experiments/runs/meme_candidates_2026_12/evaluate.py      (needs a built warehouse: cd dbt && dbt build)

A post uploaded on day D but first collected on D+3 wasn't knowable on D, so each replayed day reads only posts
whose first raw file is dated D+1 or earlier (the daily run scores the previous day). Bluesky's first run
backfilled about four weeks, so its days before that run are a reconstruction, not what a live run would have seen;
`reconstructed` marks them.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from trendscope import storage  # noqa: E402
from trendscope.ml import memes  # noqa: E402

OUT = Path(__file__).resolve().parent
START, END = date(2026, 11, 26), date(2026, 12, 21)
DATASETS = {"bluesky": "bsky_posts", "youtube": "youtube_posts"}
VARIANTS = {"chosen": {}, "no_breadth_rule": {"min_categories": 1}, "two_categories": {"min_categories": 2},
            "looser_rise_test": {"min_g2": 6.63},
            "no_burst_rule": {"min_active_days": 1, "max_day_share": 1.0}}


def first_collected() -> tuple[pd.Series, dict[str, date]]:
    """post id -> date of the first raw file holding it, and each source's first run."""
    seen, first_run = {}, {}
    for source, dataset in DATASETS.items():
        files = storage.run_files(dataset)
        first_run[source] = min(files)
        for run, path in files.items():
            for i in pd.read_parquet(path, columns=["id"])["id"]:
                seen.setdefault(i, run)
    return pd.Series(seen), first_run


def replay(day: date) -> list[dict]:
    known = POSTS["collected"] <= max(day + timedelta(days=1), FIRST_RUN["bluesky"])
    posts = POSTS[known & (POSTS["date"] <= day)]
    rows = []
    for name, change in VARIANTS.items():
        df = memes.find(posts, day, {**memes.settings(), **change})
        rows += [{"variant": name, **r} for r in df.drop(columns=["example_urls"]).to_dict("records")]
    return rows


def _init(posts, first_run):
    global POSTS, FIRST_RUN
    POSTS, FIRST_RUN = posts, first_run


def main() -> None:
    cfg = memes.settings()
    posts = memes.load_posts(END, {**cfg, "baseline_days": cfg["baseline_days"] + (END - START).days})
    collected, first_run = first_collected()
    posts["collected"] = posts["post_id"].map(collected)
    memes.phrases = lru_cache(maxsize=None)(memes.phrases)  # each post is re-read by every day and variant
    for text in posts["text"]:
        memes.phrases(text, cfg["rare_word_zipf"])
    days = [START + timedelta(days=i) for i in range((END - START).days + 1)]
    with Pool(4, _init, (posts, first_run)) as pool:
        df = pd.DataFrame([r for rows in pool.map(replay, days, chunksize=1) for r in rows])
    df["reconstructed"] = [r.as_of + timedelta(days=1) < first_run[r.source] for r in df.itertuples()]
    kept = df[df["status"] != "rejected"]
    metrics = {"days": len(days), "first_run": {k: str(v) for k, v in first_run.items()}, "variants": {}}
    for name in VARIANTS:
        k = kept[kept["variant"] == name]
        metrics["variants"][name] = {"rows": len(k), "topics": k["topic"].nunique(),
                                     "per_day": round(len(k) / len(days), 2), "days_with_none": len(days) - k["as_of"].nunique()}
    chosen = df[df["variant"] == "chosen"]
    codes = chosen.loc[chosen["status"] == "rejected", "failed"].map(lambda c: c[0])
    metrics["rejections_by_first_reason"] = codes.value_counts().to_dict()
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    cols = ["as_of", "topic", "status", "source", "accounts", "versions", "categories", "g2", "growth", "confidence",
            "reconstructed", "phrases"]
    lists = {"categories": ", ".join, "phrases": lambda p: " | ".join(p[:6])}
    chosen_kept = kept[kept["variant"] == "chosen"][cols]
    chosen_kept.assign(**{c: chosen_kept[c].map(f) for c, f in lists.items()}).to_csv(OUT / "candidates.csv", index=False)
    rej = chosen[chosen["status"] == "rejected"][["as_of", "topic", "source", "accounts", "reason", "reconstructed"]]
    rej.to_csv(OUT / "rejected.csv", index=False)
    print(json.dumps(metrics, indent=2))
    for name in VARIANTS:
        extra = set(kept.loc[kept["variant"] == name, "topic"]) - set(chosen_kept["topic"])
        print(f"{name}: adds {sorted(extra)}")


if __name__ == "__main__":
    main()
