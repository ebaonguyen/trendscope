"""Daily data health: did each source land rows today, and about as many as usual?

    python -m trendscope.health

Reads only the raw landing zone (data/raw/<dataset>/<run date>.parquet), so it works even when
dbt or scoring fails. Writes data/marts/source_health.parquet for the dashboard, adds a table to
the GitHub Actions run summary, and exits 1 when a source looks broken, which fails the daily
run so GitHub emails you.
"""
from __future__ import annotations

import os
import sys
from datetime import date

import pandas as pd
import pyarrow.parquet as pq

from . import storage

# Written by other steps or only on some days, so a missing day isn't a failure.
SKIP = {"steam_apps", "gtrends_confirm"}
# Time-limited sources that land a different share of their terms each day: only "no rows" is an alert.
PARTIAL = {"gdelt_news"}
LOW_RATIO = 0.25    # today's rows below a quarter of the usual count is "low"
BASELINE_RUNS = 14  # "usual" = median of the last 14 runs
MIN_BASELINE = 3    # runs needed before "low" can be judged


def check(today: date | None = None) -> pd.DataFrame:
    today = today or date.today()
    rows = []
    for dataset in sorted(set(storage.SCHEMAS) - SKIP):
        counts = {d: pq.ParquetFile(p).metadata.num_rows for d, p in storage.run_files(dataset).items()}
        last = max(counts, default=None)
        n = counts.pop(today, 0)
        past = [counts[d] for d in sorted(counts)[-BASELINE_RUNS:]]
        usual = float(pd.Series(past).median()) if past else None
        if not counts and not n:
            status = "not collected yet"  # e.g. no API key set; not an alert
        elif not n:
            status = f"ALERT: no rows today (last data {last})"
        elif dataset not in PARTIAL and len(past) >= MIN_BASELINE and n < LOW_RATIO * usual:
            status = f"ALERT: low, {n:,} rows vs usual {usual:,.0f}"
        else:
            status = "ok"
        rows.append({"dataset": dataset, "rows_today": n, "usual_rows": usual,
                     "last_data": last, "status": status})
    return pd.DataFrame(rows)


def main() -> int:
    df = check()
    storage.write_mart("source_health", df)
    alerts = df[df["status"].str.startswith("ALERT")]
    table = "\n".join(["| source | rows today | usual | status |", "|---|---:|---:|---|"] + [
        f"| {r.dataset} | {r.rows_today:,} | {'' if pd.isna(r.usual_rows) else f'{r.usual_rows:,.0f}'} | {r.status} |"
        for r in df.itertuples()])
    head = f"## Source health: {len(alerts)} alert(s)" if len(alerts) else "## Source health: all ok"
    print(head + "\n\n" + table)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as f:
            f.write(head + "\n\n" + table + "\n")
    for r in alerts.itertuples():
        print(f"::error title=Source health::{r.dataset}: {r.status}")
    return 1 if len(alerts) else 0


if __name__ == "__main__":
    sys.exit(main())
