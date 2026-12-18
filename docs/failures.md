# Failure log

Recurring or instructive failures and the harness change that prevents each class. Add an entry when a
failure could recur; skip one-offs.

| Date | Failure | Root cause | Impact | Immediate fix | Permanent harness change | Regression check |
|---|---|---|---|---|---|---|
| 2026-12-18 | New dataset breaks `dbt build` | `_schema.parquet` not created for a new `SCHEMAS` entry (both skill-eval agents hit it) | dbt can't read the source glob | `storage.ensure_schemas()` | `datacheck` errors on a missing schema file; data-engineering skill step | `tests/test_datacheck.py::test_missing_schema_file_is_an_error` |
| 2026-12-18 | Experiment cache never hit after a warehouse rebuild | DuckDB parallel sums differ by ~1e-12 and rows come back in a different order on identical rebuilds, so the data hash changed | every experiment re-ran cold (~3 min) | sort + round to 9 decimals before hashing | `experiment._fingerprint` | verified across two dbt builds (same fingerprint) |
| 2026-12-18 | Same research question, different numbers | two implementations of "3 recent days" treated Google Trends' 7-day window differently | conflicting recommendations | — | research skill requires stating per-source windows in the spec | skill evaluation in docs/harness.md |
| 2026-12-18 | Leaderboard mart missing `evidence`/`format` | the Dec 17 daily run predates the labelling code | dashboard hides those columns | — | datacheck warns on missing optional mart columns | `tests/test_datacheck.py::test_leaderboard_mart_columns` |
