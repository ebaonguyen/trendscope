"""Replay the detector over stored history to see how a change affects the board.

For each day in a range it scores only the data known up to that day, builds the
leaderboard (without the live Google Trends check or clustering), then looks ahead
`horizon` days to see whether each flagged series held its rise:

    held = it really rose 25%+ over the 28 days before, and the mean over the next
           `horizon` days keeps at least half that rise. Measured on days the source actually
           collected, independent of the model's own baseline, so runs with different scoring
           stay comparable. Left empty when there are under 7 days before to judge.

That's a proxy for "real trend, not a one-day blip", not ground truth. Terms marked in
data/review/leaderboard_review.csv add real precision (real / marked).

    python -m trendscope.ml.backtest --start 2026-12-01 --end 2026-12-14
    python -m trendscope.ml.backtest --days 14 --out /tmp/bt.csv

Needs the dbt warehouse (make transform). Compare runs before and after a change.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

import pandas as pd

from .. import review
from ..config import detection
from . import score, scoring

HOLD_SHARE = 0.5  # share of the lift the next days must keep to count as held
MIN_RISE = 1.25   # the "now" window must really be 25%+ above the days before, or it's a miss


def replay(sig: pd.DataFrame, days: list[date], cfg: dict, horizon: int = 7) -> pd.DataFrame:
    """One row per (as_of, flagged term), with whether its top series held up afterwards."""
    sig = sig.assign(date=pd.to_datetime(sig["date"]).dt.date)
    last = sig["date"].max()
    covered = scoring._covered(sig, sorted(sig["date"].unique()))
    series = sig.groupby(["source", "category", "term", "date"])["value"].sum().sort_index()
    overrides = cfg.get("source_overrides", {})
    rows = []
    for as_of in days:
        scores, _ = score.compute_scores(sig[sig["date"] <= as_of], as_of, cfg)
        if scores.empty:
            continue
        board = scoring.leaderboard(scores, top_k=cfg["top_k"], **cfg.get("leaderboard", {}))
        if board.empty:
            continue
        top = (scores[scores["term"].isin(board["term"])].sort_values("emergence_score", ascending=False)
               .drop_duplicates("term").set_index("term"))
        complete = as_of + timedelta(days=horizon) <= last
        for b in board.itertuples():
            t = top.loc[b.term]
            held = pd.NA
            if complete:
                recent = overrides.get(t["source"], {}).get("recent_days", cfg["recent_days"])
                s = series.loc[(t["source"], t["category"], b.term)]
                days = s.index if t["source"] in scoring.WATCHLIST_SOURCES else covered.index[covered[t["source"]]]
                held = _held(s, days, as_of - timedelta(days=recent - 1),
                             as_of, horizon, cfg["baseline_days"])
            rows.append({"as_of": as_of, "term": b.term, "category": b.category, "source": t["source"],
                         "trend_score": b.trend_score, "zscore": t["zscore"], "velocity": t["velocity"],
                         "is_new": t["is_new"], "cooling": t["cooling"], "held": held})
    return pd.DataFrame(rows, columns=["as_of", "term", "category", "source", "trend_score", "zscore",
                                       "velocity", "is_new", "cooling", "held"])


def _held(s: pd.Series, days, recent_start: date, as_of: date, horizon: int, baseline_days: int):
    """s: one series by date; days: the days its source collected. NA if there's too little before to judge."""
    s = s.reindex(days, fill_value=0.0)  # collected day without the term = 0

    def window(a, b):
        return s[(s.index >= a) & (s.index <= b)]

    before = window(recent_start - timedelta(days=baseline_days), recent_start - timedelta(days=1))
    if len(before) < scoring.MIN_BASELINE_DAYS:
        return pd.NA
    before = float(before.mean())
    now = float(window(recent_start, as_of).mean())
    after = window(as_of + timedelta(days=1), as_of + timedelta(days=horizon))
    after = float(after.mean()) if len(after) else 0.0
    return bool(now >= MIN_RISE * before and now > 0 and after >= before + HOLD_SHARE * (now - before))


def summarize(flags: pd.DataFrame, labels: pd.DataFrame | None = None) -> dict:
    """Board size, how often flags held up, and precision on hand-labelled terms."""
    if flags.empty:
        return {"days_with_board": 0, "flags": 0, "unique_terms": 0, "avg_board": 0.0,
                "hold_rate": None, "labelled": 0, "precision": None}
    held = flags["held"].dropna().astype(bool)
    out = {
        "days_with_board": int(flags["as_of"].nunique()),
        "flags": len(flags),
        "unique_terms": int(flags["term"].nunique()),
        "avg_board": round(len(flags) / flags["as_of"].nunique(), 1),
        "hold_rate": round(float(held.mean()), 3) if len(held) else None,
        "labelled": 0, "precision": None,
    }
    if labels is not None and not labels.empty:
        marked = labels[labels["verdict"].isin(review.VERDICTS)].set_index("term")["verdict"]
        v = pd.Series(flags["term"].unique()).map(marked).dropna()
        out["labelled"] = len(v)
        out["precision"] = round(float((v == "real").mean()), 3) if len(v) else None
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--start", type=date.fromisoformat)
    p.add_argument("--end", type=date.fromisoformat)
    p.add_argument("--days", type=int, default=14, help="if no --start: this many days back from --end")
    p.add_argument("--horizon", type=int, default=7)
    p.add_argument("--out", help="write every flag to this CSV")
    a = p.parse_args(argv)
    end = a.end or score.default_as_of()
    start = a.start or end - timedelta(days=a.days - 1)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    flags = replay(score.load_signals(), days, detection(), a.horizon)
    if a.out:
        flags.to_csv(a.out, index=False)
    pd.set_option("display.width", 200)
    print(flags.groupby("as_of").agg(board=("term", "size"), held=("held", lambda h: h.dropna().astype(bool).sum()),
                                     terms=("term", lambda t: ", ".join(t[:6]))).to_string())
    for k, v in summarize(flags, review.load()).items():
        print(f"{k:>16}: {v}")


if __name__ == "__main__":
    main()
