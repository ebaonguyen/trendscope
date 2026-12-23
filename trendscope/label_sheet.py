"""Blind label sheet for missed trends: candidates the model scored but never flagged.

Every verdict in data/review/leaderboard_review.csv is for a term the model did flag, so precision can be
measured but recall can't. This samples rising terms that never reached the board, with example posts and no
scores (so the model can't sway the verdict), for the owner to mark like the review log:

    python -m trendscope.label_sheet --start 2026-11-24 --end 2026-12-20    # writes data/review/missed_trends.csv
    python -m trendscope.label_sheet --estimate                             # recall, once verdicts are in

The sample is uniform over the pool, so pool size x share marked real estimates how many real trends were
missed. An existing sheet is never overwritten (it may hold verdicts).
"""
from __future__ import annotations

import argparse
import math
from datetime import date, timedelta

import pandas as pd

from . import review
from .config import DATA_DIR, detection
from .ml import backtest, experiment, score

PATH = DATA_DIR / "review" / "missed_trends.csv"
COLS = ["term", "category", "source", "day", "examples", "verdict", "note", "pool_size"]


def pool(scores: pd.DataFrame, flagged: set[str], min_velocity: float) -> pd.DataFrame:
    """One row per rising term that never made the board: its strongest day, series and category."""
    s = scores[(scores["velocity"] >= min_velocity) & ~scores["term"].isin(flagged)]
    return s.sort_values("emergence_score", ascending=False).drop_duplicates("term")


def sample(candidates: pd.DataFrame, posts: pd.DataFrame, n: int, seed: int = 0, recent_days: int = 3) -> pd.DataFrame:
    """n random candidates in random order, each with up to 3 different post titles from its window."""
    picked = candidates.sample(min(n, len(candidates)), random_state=seed)
    hits = score._posts_per_term(picked, posts)
    rows = []
    for r in picked.itertuples():
        mine = posts.loc[hits[r.term]]
        mine = mine[(mine["source"] == r.source) & (mine["date"] <= r.as_of)
                    & (mine["date"] > r.as_of - timedelta(days=recent_days))]
        titles = mine["text"].str.split("\n").str[0].str.strip(" |").str[:140].drop_duplicates().head(3)
        rows.append({"term": r.term, "category": r.category, "source": r.source, "day": r.as_of,
                     "examples": " // ".join(titles), "verdict": "", "note": "", "pool_size": len(candidates)})
    return pd.DataFrame(rows, columns=COLS)


def estimate(sheet: pd.DataFrame, real_flagged: int) -> dict:
    """Recall = real flagged / (real flagged + estimated real missed), with a 95% Wilson range on the share."""
    marked = sheet[sheet["verdict"].isin(review.VERDICTS)]
    n = len(marked)
    if not n:
        return {"marked": 0, "recall": None}
    size, p, z = int(sheet["pool_size"].astype(int).iloc[0]), float((marked["verdict"] == "real").mean()), 1.96
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)

    def recall(share: float) -> float:
        found = real_flagged + size * share
        return round(real_flagged / found, 3) if found else 0.0

    return {"marked": n, "real_share_of_missed": round(p, 3), "recall": recall(p),
            "recall_low": recall(mid + half), "recall_high": recall(max(mid - half, 0.0))}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--start", type=date.fromisoformat)
    p.add_argument("--end", type=date.fromisoformat, default=score.default_as_of())
    p.add_argument("--n", type=int, default=60)
    p.add_argument("--estimate", action="store_true", help="recall from the verdicts filled in so far")
    a = p.parse_args(argv)
    if a.estimate:
        labels = review.load()
        print(estimate(pd.read_csv(PATH, dtype=str, keep_default_na=False), int((labels["verdict"] == "real").sum())))
        return
    if PATH.exists():
        p.error(f"{PATH} exists and may hold verdicts; move it away to draw a new sample")
    start = a.start or a.end - timedelta(days=27)
    cfg, days = detection(), [start + timedelta(days=i) for i in range((a.end - start).days + 1)]
    sig, fetches = score.load_signals(), backtest.gtrends_fetches()
    kept: list[pd.DataFrame] = []

    def keep(scores, *_):
        kept.append(scores)
        return scores

    flags = experiment.replay(sig, days, cfg, transform=keep, fetches=fetches)
    seen = set(flags["term"]) | set(review.load()["term"])
    candidates = pool(pd.concat(kept, ignore_index=True), seen, cfg["leaderboard"]["min_velocity"])
    sheet = sample(candidates, score.load_posts(start - timedelta(days=cfg["recent_days"])), a.n,
                   recent_days=cfg["recent_days"])
    sheet.to_csv(PATH, index=False)
    print(f"wrote {len(sheet)} of {len(candidates)} missed candidates to {PATH}")


if __name__ == "__main__":
    main()
