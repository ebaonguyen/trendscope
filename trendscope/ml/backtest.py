"""Replay the detector over stored history to see how a change affects the board.

For each day in a range it scores only the data known up to that day, builds the
leaderboard (without the live Google Trends check or clustering), then looks ahead
`horizon` days to see whether each flagged series held its rise:

    held = it really rose 25%+ over the 28 days before, and the mean over the next
           `horizon` days keeps at least half that rise. Measured on days the source actually
           collected, independent of the model's own baseline, so runs with different scoring
           stay comparable. Left empty when there are under 7 days before to judge.

That's a proxy for "real trend, not a one-day blip", not ground truth. Terms marked in
data/review/leaderboard_review.csv give the real measure: precision (real / marked), real terms
found, noise flagged, and the same per category and source. Also reported: days from first flag
to the series' peak (lead time) and how much the board changes day to day.

Google Trends rescales every fetch to its own maximum, so each day is replayed with the newest
fetch that existed then (the raw files keep one per run day), never a later one. Days before the
first stored fetch have no Google Trends data.

    python -m trendscope.ml.backtest --start 2026-12-01 --end 2026-12-14
    python -m trendscope.ml.backtest --days 14 --out /tmp/bt.csv

Needs the dbt warehouse (make transform). Compare runs before and after a change.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

import pandas as pd

from .. import review, storage
from ..config import detection
from . import score, scoring

HOLD_SHARE = 0.5  # share of the lift the next days must keep to count as held
MIN_RISE = 1.25   # the "now" window must really be 25%+ above the days before, or it's a miss


def gtrends_fetches() -> dict[date, pd.DataFrame]:
    """Each stored Google Trends fetch (signal rows), by the day it ran."""
    out = {}
    for run, path in storage.run_files("gtrends").items():
        df = pd.read_parquet(path, columns=["date", "source", "category", "term", "value", "fetched_at"])
        df = df[df["fetched_at"] == df.groupby(df["term"].str.lower())["fetched_at"].transform("max")]
        out[run] = df.assign(date=pd.to_datetime(df["date"]).dt.date, term=df["term"].str.lower(),
                             docs=float("nan")).drop(columns="fetched_at")
    return out


def _known_on(sig: pd.DataFrame, as_of: date, fetches: dict[date, pd.DataFrame] | None) -> pd.DataFrame:
    """The signals a run scoring `as_of` could have seen (it runs the next morning)."""
    sig = sig[sig["date"] <= as_of]
    if fetches is None:
        return sig
    runs = [d for d in fetches if d <= as_of + timedelta(days=1)]
    gt = fetches[max(runs)] if runs else sig.iloc[:0]
    return pd.concat([sig[sig["source"] != "google_trends"], gt[gt["date"] <= as_of]], ignore_index=True)


def replay(sig: pd.DataFrame, days: list[date], cfg: dict, horizon: int = 7,
           fetches: dict[date, pd.DataFrame] | None = None) -> pd.DataFrame:
    """One row per (as_of, flagged term), with whether its top series held up afterwards.

    fetches: Google Trends fetches by run day (gtrends_fetches()); None scores with `sig` as is.
    """
    sig = sig.assign(date=pd.to_datetime(sig["date"]).dt.date)
    last = sig["date"].max()
    covered = scoring._covered(sig, sorted(sig["date"].unique()))
    series = sig.groupby(["source", "category", "term", "date"])["value"].sum().sort_index()
    overrides = cfg.get("source_overrides", {})
    row_days = scoring.WATCHLIST_SOURCES | scoring.list_args(cfg).get("observed_only", frozenset())
    rows = []
    posts = score.filter_posts(cfg, min(days) - timedelta(days=cfg["recent_days"])) if days else None
    for as_of in days:
        scores, _ = score.compute_scores(_known_on(sig, as_of, fetches), as_of, cfg, posts)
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
            try:
                s = series.loc[(t["source"], t["category"], b.term)]
            except KeyError:  # a series only an older Google Trends fetch had
                s = pd.Series(dtype=float)
            if complete and len(s):
                recent = overrides.get(t["source"], {}).get("recent_days", cfg["recent_days"])
                days = s.index if t["source"] in row_days else covered.index[covered[t["source"]]]
                held = _held(s, days, as_of - timedelta(days=recent - 1),
                             as_of, horizon, cfg["baseline_days"])
            after = s[s.index >= as_of - timedelta(days=cfg["baseline_days"])]
            peak = (after.idxmax() - as_of).days if len(after) else pd.NA
            rows.append({"as_of": as_of, "term": b.term, "category": b.category, "source": t["source"],
                         "trend_score": b.trend_score, "zscore": t["zscore"], "velocity": t["velocity"],
                         "is_new": t["is_new"], "cooling": t["cooling"], "held": held,
                         "days_to_peak": peak})
    return pd.DataFrame(rows, columns=["as_of", "term", "category", "source", "trend_score", "zscore",
                                       "velocity", "is_new", "cooling", "held", "days_to_peak"])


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
    """Board size and churn, how often flags held up, and precision on hand-labelled terms."""
    out = {"days_with_board": 0, "flags": 0, "unique_terms": 0, "avg_board": 0.0, "board_overlap": None,
           "hold_rate": None, "labelled": 0, "precision": None, "real_found": 0, "noise_flagged": 0,
           "lead_days_real": None}
    if flags.empty:
        return out
    held = flags["held"].dropna().astype(bool)
    boards = flags.groupby("as_of")["term"].agg(set).sort_index().tolist()
    overlap = [len(a & b) / len(a | b) for a, b in zip(boards, boards[1:], strict=False)]
    out.update({
        "days_with_board": int(flags["as_of"].nunique()),
        "flags": len(flags),
        "unique_terms": int(flags["term"].nunique()),
        "avg_board": round(len(flags) / flags["as_of"].nunique(), 1),
        "board_overlap": round(sum(overlap) / len(overlap), 2) if overlap else None,
        "hold_rate": round(float(held.mean()), 3) if len(held) else None,
    })
    terms = by_term(flags, labels)
    marked = terms.dropna(subset=["verdict"])
    if len(marked):
        real = marked[marked["verdict"] == "real"]
        out.update({"labelled": len(marked), "precision": round(float((marked["verdict"] == "real").mean()), 3),
                    "real_found": len(real), "noise_flagged": int((marked["verdict"] == "noise").sum()),
                    "lead_days_real": _median(real["days_to_peak"])})
    return out


def by_term(flags: pd.DataFrame, labels: pd.DataFrame | None) -> pd.DataFrame:
    """One row per flagged term: its first flag, top source, days on the board and verdict."""
    first = flags.sort_values(["as_of", "trend_score"], ascending=[True, False]).drop_duplicates("term")
    terms = first[["term", "category", "source", "as_of", "days_to_peak"]].assign(
        days=first["term"].map(flags.groupby("term")["as_of"].nunique()))
    verdicts = pd.Series(dtype=str)
    if labels is not None and not labels.empty:
        verdicts = labels[labels["verdict"].isin(review.VERDICTS)].set_index("term")["verdict"]
    return terms.assign(verdict=terms["term"].map(verdicts)).reset_index(drop=True)


def breakdown(flags: pd.DataFrame, labels: pd.DataFrame | None, by: str) -> pd.DataFrame:
    """Labelled terms, real ones and precision per category or source."""
    m = by_term(flags, labels).dropna(subset=["verdict"])
    g = m.groupby(by)["verdict"]
    return pd.DataFrame({"labelled": g.size(), "real": g.agg(lambda v: int((v == "real").sum())),
                         "precision": g.agg(lambda v: round(float((v == "real").mean()), 2))})


def _median(x) -> float | None:
    x = pd.to_numeric(x, errors="coerce").dropna()
    return float(x.median()) if len(x) else None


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
    flags = replay(score.load_signals(), days, detection(), a.horizon, gtrends_fetches())
    if a.out:
        flags.to_csv(a.out, index=False)
    pd.set_option("display.width", 200)
    print(flags.groupby("as_of").agg(board=("term", "size"), held=("held", lambda h: h.dropna().astype(bool).sum()),
                                     terms=("term", lambda t: ", ".join(t[:6]))).to_string())
    labels = review.load()
    for k, v in summarize(flags, labels).items():
        print(f"{k:>16}: {v}")
    for by in ("category", "source"):
        print(breakdown(flags, labels, by).to_string())


if __name__ == "__main__":
    main()
