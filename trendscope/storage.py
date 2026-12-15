"""Storage layer: append-only daily Parquet files, queried through DuckDB.

Layout
  data/raw/<dataset>/<YYYY-MM-DD>.parquet   one file per dataset per run day
  data/marts/<table>.parquet                derived tables the dashboard reads

Parquet keeps the repo diff-friendly (one new small file per day) and DuckDB
reads the whole folder with a glob, so there's no database server to run.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from .config import MARTS_DIR, RAW_DIR


def write_raw(dataset: str, df: pd.DataFrame, run_date: date | None = None) -> Path | None:
    if df is None or df.empty:
        return None
    run_date = run_date or date.today()
    out = RAW_DIR / dataset / f"{run_date.isoformat()}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():  # re-running the same day merges instead of clobbering
        df = pd.concat([pd.read_parquet(out), df], ignore_index=True).drop_duplicates()
    df.to_parquet(out, index=False)
    return out


def write_mart(table: str, df: pd.DataFrame) -> Path:
    MARTS_DIR.mkdir(parents=True, exist_ok=True)
    out = MARTS_DIR / f"{table}.parquet"
    df.to_parquet(out, index=False)
    return out


def raw_glob(dataset: str) -> str:
    return str(RAW_DIR / dataset / "*.parquet")


def has_raw(dataset: str) -> bool:
    return any((RAW_DIR / dataset).glob("*.parquet"))


def query(sql: str, **params) -> pd.DataFrame:
    """Run SQL against raw data. Use {dataset} placeholders, e.g. FROM {reddit_posts}."""
    datasets = {p.name: f"read_parquet('{raw_glob(p.name)}', union_by_name=true)"
                for p in RAW_DIR.glob("*") if p.is_dir() and has_raw(p.name)}
    with duckdb.connect() as con:
        return con.execute(sql.format(**datasets), params or None).df()
