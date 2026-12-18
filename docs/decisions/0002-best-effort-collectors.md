# 0002. Collectors are best-effort

- **Date:** 2026-12-18 (recorded; the design predates this record)
- **Status:** accepted
- **Revisit:** no

## Context and problem
About 25 free APIs, several unofficial (pytrends, Roblox explore, Bluesky trending), break or rate-limit often.
One failure must not cost the other sources' data, since snapshot sources can't backfill.

## Decision
Each source is its own Dagster asset wrapped by `definitions._land` / `_land_many`: any exception logs a
warning and records 0 rows. HTTP uses `ingest/http.py: fetch` (retries 429/5xx with backoff, `None` on 403/404).
`trendscope.health` then alerts when a source landed nothing or under a quarter of its usual rows, and the daily
workflow commits data before failing on alerts.

## Consequences
- A broken source is silent in the pipeline and loud only in health: always check `source_health` after ingest changes.
- Collector code should return partial results rather than raise mid-way.
- Tests must cover the "API down" path for a new collector (returns an empty frame, no exception).
