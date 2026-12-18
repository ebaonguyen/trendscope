---
name: trendscope-data-engineering
description: Add or change a Trendscope data source, collector, raw Parquet schema, dbt model or DuckDB query. Use for new APIs, pagination, rate limits, retries, schema changes, duplicates, provenance and partial source failures.
---

# Trendscope data engineering

Rules and touch points are in [docs/data-contracts.md](../../../docs/data-contracts.md). Read it first; this
file is the procedure.

## Before writing code
1. A new source needs the human's approval (task contract `approval_required`). Evaluate it first: what it
   measures that existing sources don't, auth/quota, whether it can backfill, terms of use.
2. Find the closest existing collector and copy its shape: posts → `ingest/hackernews.py` (paged API,
   backfill) or `ingest/bluesky.py` (auth + queries); level/chart → `ingest/charts.py`; snapshot →
   `ingest/steam.py`. Don't invent a new pattern.

## Implementing
- HTTP only via `ingest/http.py` (`get_json` / `fetch`): it already retries 429/5xx, backs off and returns
  `None` on 403/404. Treat `None` and missing keys as "no data", never raise past the asset.
- Pagination: stop on an empty page or the API's own page count; cap pages per run; keep `pause` polite.
- Post rows through `storage.posts_frame` (drops duplicate ids). Ids are prefixed `<source>_`. Timestamps UTC.
- Put the account that posted in `channel` when the API gives one, and add a `when '<source>' then channel` case
  to the `author` expression in `stg_posts.sql`; otherwise one account repeating a word counts many times.
- Schema: add or change the entry in `storage.SCHEMAS`; adding a column is fine (older files read it as null);
  renaming or retyping a column breaks every old file: don't, add a new column instead.
- Walk the touch-point list in data-contracts.md top to bottom; the usual misses are the dbt `accepted_values`
  list in `dbt/models/schema.yml`, the `stg_posts.sql` union, and the empty `_schema.parquet` for a new dataset
  (`python -c "from trendscope import storage; storage.ensure_schemas()"`, commit the file; dbt fails without it,
  `datacheck` reports it).
- Keys: read with `os.environ.get`, skip the source cleanly when missing (see `ingest/twitch.py`). Never print
  or log a key, a token or a full auth header. New secrets also go in `.env.example` and `daily.yml` env (ask first).
- dbt: models select columns by name; heavy models that several readers use are tables (`stg_posts`).
  DuckDB: push filters into SQL, don't load whole tables into pandas to filter.

## Tests (no network)
Monkeypatch the module's `get_json`/`fetch` with a recorded payload (pattern: `tests/test_gdelt.py`,
`tests/test_charts.py`). Cover: normal parse, empty/None response returns an empty frame, one bad item
doesn't drop the rest, schema conformance (`storage._conform(dataset, df)` doesn't raise).

## Verify
`python scripts/harness/verify.py` (picks quick + data + pipeline for these paths). For a new source also
`--tier e2e`, and prove its terms reach `fct_term_signals`: land ~40 days of synthetic rows with
`storage.write_raw` under a scratch `TRENDSCOPE_ROOT`/`TRENDSCOPE_DATA` (never the real `data/`), `dbt build`,
query `fct_term_signals where source = '<source>'`, then `cd dbt && dbt parse --quiet` back on real data.
Snapshot sources need ~10 daily runs before scoring: tell the owner. Then check: `python -m trendscope.datacheck` shows no new errors, and the dataset appears in
`python -m trendscope.health` output. Report what ran, what didn't (e.g. live API not reachable) and why.
