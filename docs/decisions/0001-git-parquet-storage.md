# 0001. Raw and mart data live in git as Parquet

- **Date:** 2026-12-18 (recorded; the design predates this record)
- **Status:** accepted
- **Revisit:** yes, when the repo passes ~1 GB or a source needs more than a few MB a day

## Context and problem
The project runs on free tiers: GitHub Actions for compute, Streamlit Community Cloud for the dashboard. It needs
history (28-day baselines, backtests) and some sources can't backfill.

## Options considered
1. Parquet in git, DuckDB rebuilt by dbt each run (current).
2. MotherDuck / hosted Postgres (free tiers, but credentials, quotas and a second system of record).
3. Object storage (S3/R2) with a manifest.

## Decision
Option 1. `data/raw/<dataset>/<day>.parquet` is append-only; `data/warehouse.duckdb` is rebuilt and ignored;
`data/marts/*.parquet` are small exports the dashboard reads. MotherDuck stays an optional dbt target.

## Reasoning
No server, no secrets for storage, every day's data is versioned and reviewable, and the dashboard deploys from
the repo. Data is ~16 MB.

## Consequences
- Raw files must never be edited by hand (enforced: `.claude/settings.json` denies edits under `data/raw/`).
- `data/mlflow.db` is a committed binary: concurrent writers conflict; experiments log elsewhere (`.cache/`).
- Repo size grows daily; prune or move to LFS if it gets large (revisit trigger above).
