"""Review log: was each leaderboard term a real trend?

data/review/leaderboard_review.csv gets one row per term the first time it reaches the
leaderboard (first_seen, last_seen and peak_score keep updating). Once a week, fill in
`verdict` with one of:

    real      a genuine emerging trend
    noise     not a trend (its word becomes a config/blocklist.txt suggestion)
    too_late  real, but already mainstream when it was flagged

Edit the file on GitHub (pencil icon) or in any spreadsheet app. The daily run keeps your
verdicts and notes. The dashboard's Review tab shows precision per week and the suggestions.
"""
from __future__ import annotations

import pandas as pd

from .config import DATA_DIR
from .ml.quality import _covered, blocklist

PATH = DATA_DIR / "review" / "leaderboard_review.csv"
COLS = ["term", "category", "first_seen", "last_seen", "peak_score", "verdict", "note"]
VERDICTS = ["real", "noise", "too_late"]


def load() -> pd.DataFrame:
    if not PATH.exists():
        return pd.DataFrame(columns=COLS)
    df = pd.read_csv(PATH, dtype=str, keep_default_na=False)
    df["peak_score"] = pd.to_numeric(df["peak_score"], errors="coerce")  # hand edits must not break the run
    df["verdict"] = df["verdict"].str.strip().str.lower()
    return df


def update(board: pd.DataFrame) -> pd.DataFrame:
    """Add new leaderboard terms; refresh last_seen and peak_score for ones already logged."""
    df = load()
    if board.empty:
        return df
    as_of = str(board["as_of"].iloc[0])
    best = board.groupby("term")["trend_score"].max()
    new = best.index.difference(df["term"])
    category = board.groupby("term")["category"].first()
    df = pd.concat([df, pd.DataFrame({"term": new, "category": category[new].values, "first_seen": as_of})],
                   ignore_index=True)
    today = df["term"].map(best)
    df.loc[today.notna(), "last_seen"] = as_of
    df["peak_score"] = pd.concat([df["peak_score"], today], axis=1).max(axis=1).round(1)
    df = df[COLS].sort_values(["first_seen", "peak_score"], ascending=[True, False]).fillna("")
    PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(PATH, index=False)
    return df


def precision(df: pd.DataFrame) -> pd.DataFrame:
    """Verdict counts and precision (real / marked) per week first seen, newest first, plus all weeks."""
    marked = df[df["verdict"].isin(VERDICTS)]
    if marked.empty:
        return pd.DataFrame(columns=["week", *VERDICTS, "unmarked", "precision"])
    week = pd.to_datetime(df["first_seen"]).dt.to_period("W").dt.start_time.dt.date.astype(str)
    counts = pd.crosstab(week, df["verdict"].where(df["verdict"].isin(VERDICTS), "unmarked"))
    counts = counts.reindex(columns=[*VERDICTS, "unmarked"], fill_value=0).sort_index(ascending=False)
    counts.loc["all weeks"] = counts.sum()
    counts["precision"] = counts["real"] / counts[VERDICTS].sum(axis=1).replace(0, pd.NA)
    return counts.rename_axis("week").reset_index()


def blocklist_suggestions(df: pd.DataFrame) -> list[str]:
    """Terms marked noise that config/blocklist.txt doesn't already cover."""
    block = blocklist()
    return sorted(t for t in df.loc[df["verdict"] == "noise", "term"] if not _covered(t, block))
