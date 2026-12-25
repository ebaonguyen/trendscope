"""Data verification for the landing zone and the dashboard marts. Read-only: it never edits or deletes data.

    python -m trendscope.datacheck            # table + exit 1 on errors
    python -m trendscope.datacheck --json     # machine-readable (used by scripts/harness/verify.py)

Checks, per raw dataset (data/raw/<dataset>/<run date>.parquet, schemas in trendscope.storage.SCHEMAS):
  schema       columns and types match SCHEMAS (string/large_string count as the same, and so do whole
               numbers stored as floats because some are missing). Missing columns in
               files written before a column was added are a warning (dbt reads them as null).
  nulls        key columns are never null
  duplicates   no exact duplicate rows, and no duplicate keys, inside one run file
  timestamps   none in the future (beyond the run date + 1 day) or before 2000
  run gaps     no missing run dates between a dataset's first and last file (sources that can't backfill
               lose those days for good)
  freshness    the newest run file is at most 2 days old (skipped with --no-freshness, e.g. on a stale checkout)
Marts: every mart the dashboard loads exists and reads; the leaderboard has the columns the app uses.

Volume against the usual count is trendscope.health's job (it runs in the daily workflow); not repeated here.
Errors fail the check; warnings are reported for a human or the data-quality skill to judge.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from . import storage
from .config import MARTS_DIR

# Columns that identify a row inside one run file. Datasets not listed are checked for exact duplicates only.
KEYS = {
    "reddit_posts": ["id"], "hn_posts": ["id"], "bsky_posts": ["id"], "youtube_posts": ["id"],
    "yt_video_stats": ["video_id", "fetched_at"], "yt_video_meta": ["video_id", "fetched_at"],
    "wiki_pageviews": ["date", "category", "term"], "wiki_top": ["date", "article"],
    "steam_apps": ["appid"],
}
NOT_NULL = {name: [c for c in ("id", "video_id", "date", "term", "appid", "source") if c in s.names]
            for name, s in storage.SCHEMAS.items()}
# Marts app/streamlit_app.py loads, and leaderboard columns it reads.
DASHBOARD_MARTS = ["leaderboard", "timeseries", "sample_posts", "wiki_breakouts", "leaderboard_history",
                   "youtube_top_shorts", "games_movers", "memes_now", "youtube_rising_terms", "source_status",
                   "source_counts", "games_now", "games_rising", "charts_now", "media_movers", "trend_scores",
                   "source_health", "term_visuals", "rejected_terms", "rejected_history"]
LEADERBOARD_COLS = ["term", "category", "trend_score", "sources", "velocity", "zscore", "is_new", "as_of"]
LEADERBOARD_OPTIONAL = ["evidence", "format", "cooling", "confirmed_by", "confidence", "score_z"]  # the app hides these when a mart predates them
NO_GAP_CHECK = {"steam_apps", "gtrends_confirm"}  # written only on some days


def _norm(t: pa.DataType) -> str:
    if pa.types.is_list(t) or pa.types.is_large_list(t):  # writers name the item field "item" or "element"
        return f"list<{_norm(t.value_type)}>"
    return "string" if t in (pa.string(), pa.large_string()) else str(t)


def _wrong_type(got: pa.Field, want: pa.Field, path) -> bool:
    if _norm(got.type) == _norm(want.type):
        return False
    if pa.types.is_integer(want.type) and pa.types.is_floating(got.type):
        # pandas stores a whole-number column with gaps as floats; that's only wrong if a value has a fraction
        values = pd.read_parquet(path, columns=[want.name])[want.name].dropna()
        return bool((values % 1 != 0).any())
    return True


def _issue(out, level, dataset, check, detail):
    out.append({"level": level, "dataset": dataset, "check": check, "detail": detail})


def check_raw(dataset: str, today: date, freshness: bool = True) -> list[dict]:
    out: list[dict] = []
    schema = storage.SCHEMAS[dataset]
    if not (storage.RAW_DIR / dataset / "_schema.parquet").exists():
        _issue(out, "error", dataset, "schema", "no _schema.parquet: dbt can't read the dataset "
               "(run `python -c 'from trendscope import storage; storage.ensure_schemas()'` and commit it)")
    files = storage.run_files(dataset)
    if not files:
        return out  # never collected (no API key yet); trendscope.health reports this
    missing_cols: dict[str, list[str]] = {}
    for run, path in files.items():
        got = pq.read_schema(path)
        extra = [n for n in got.names if n not in schema.names]
        if extra:
            _issue(out, "error", dataset, "schema", f"{run}: unexpected columns {extra}")
        for f in schema:
            if f.name not in got.names:
                missing_cols.setdefault(f.name, []).append(str(run))
            elif _wrong_type(got.field(f.name), f, path):
                _issue(out, "error", dataset, "schema",
                       f"{run}: {f.name} is {got.field(f.name).type}, expected {f.type}")
        df = pd.read_parquet(path)
        if df.empty:
            continue
        for col in NOT_NULL[dataset]:
            if col in df and (n := int(df[col].isna().sum())):
                _issue(out, "error", dataset, "nulls", f"{run}: {n} null {col}")
        hashable = df[[c for c in df.columns if not df[c].map(lambda v: isinstance(v, list | tuple | np.ndarray)).any()]]
        if n := int(hashable.duplicated().sum()):
            _issue(out, "warning", dataset, "duplicates", f"{run}: {n} exact duplicate rows")
        if (keys := KEYS.get(dataset)) and set(keys) <= set(df.columns):
            if n := int(df.duplicated(keys).sum()):
                _issue(out, "warning", dataset, "duplicates", f"{run}: {n} rows share a key {keys}")
        for col in [f.name for f in schema if pa.types.is_timestamp(f.type) or pa.types.is_date(f.type)]:
            if col not in df:
                continue
            ts = pd.to_datetime(df[col], utc=True, errors="coerce").dropna()
            late = int((ts > pd.Timestamp(run + timedelta(days=2), tz="UTC")).sum())
            early = int((ts < pd.Timestamp("2000-01-01", tz="UTC")).sum())
            if late or early:
                _issue(out, "warning", dataset, "timestamps",
                       f"{run}: {col} has {late} after the run date and {early} before 2000")
    for col, runs in missing_cols.items():
        _issue(out, "warning", dataset, "schema",
               f"{col} missing in {len(runs)} older file(s) ({runs[0]}..{runs[-1]}), read as null")
    runs = sorted(files)
    if dataset not in NO_GAP_CHECK:
        expected = {runs[0] + timedelta(days=i) for i in range((runs[-1] - runs[0]).days + 1)}
        if gaps := sorted(expected - set(runs)):
            _issue(out, "warning", dataset, "run gaps", f"{len(gaps)} missing run day(s): {[str(g) for g in gaps[:5]]}")
    if freshness and (today - runs[-1]).days > 2:
        _issue(out, "warning", dataset, "freshness", f"newest run is {runs[-1]}")
    return out


def check_marts() -> list[dict]:
    out: list[dict] = []
    for name in DASHBOARD_MARTS:
        p = MARTS_DIR / f"{name}.parquet"
        if not p.exists():
            _issue(out, "warning", f"marts/{name}", "missing", "the dashboard shows an empty section")
            continue
        try:
            cols = pq.read_schema(p).names
        except Exception as e:  # noqa: BLE001
            _issue(out, "error", f"marts/{name}", "unreadable", str(e))
            continue
        if name == "leaderboard":
            if missing := [c for c in LEADERBOARD_COLS if c not in cols]:
                _issue(out, "error", "marts/leaderboard", "columns", f"missing {missing}")
            if missing := [c for c in LEADERBOARD_OPTIONAL if c not in cols]:
                _issue(out, "warning", "marts/leaderboard", "columns", f"missing {missing} (written by older code?)")
            if pq.ParquetFile(p).metadata.num_rows == 0:
                _issue(out, "warning", "marts/leaderboard", "empty", "no terms on the board")
    return out


def run(today: date | None = None, freshness: bool = True) -> list[dict]:
    today = today or date.today()
    issues = [i for ds in storage.SCHEMAS for i in check_raw(ds, today, freshness)]
    return issues + check_marts()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Check raw data and marts (read-only).")
    p.add_argument("--json", action="store_true")
    p.add_argument("--no-freshness", action="store_true")
    a = p.parse_args(argv)
    issues = run(freshness=not a.no_freshness)
    errors = sum(i["level"] == "error" for i in issues)
    if a.json:
        print(json.dumps({"errors": errors, "warnings": len(issues) - errors, "issues": issues}, indent=1))
    else:
        for i in issues:
            print(f"{i['level']:>7}  {i['dataset']:<22} {i['check']:<11} {i['detail']}")
        print(f"datacheck: {errors} error(s), {len(issues) - errors} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
