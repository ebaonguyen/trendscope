# Data contracts

The rules every dataset follows, and where a change has to land. Column types are defined once, in
`trendscope/storage.py: SCHEMAS`; this file doesn't repeat them. Source setup (keys, quotas) is in the
README's "Set up the API keys"; what each source watches is in `config/sources.yaml`.

## Landing zone (`data/raw/`)

- `data/raw/<dataset>/<run date>.parquet`: one file per dataset per run day, written only by
  `storage.write_raw` from a Dagster ingest asset. **Append-only**: never edit or delete files by hand; a
  re-run on the same day merges (`concat + drop_duplicates()` on whole rows). Git is the backup and the history
  ([0001](decisions/0001-git-parquet-storage.md)).
- `_schema.parquet`: an empty file with the current columns, so dbt can read a dataset before it lands rows
  (`ensure_schemas`). dbt reads every file with `union_by_name`, so a column added later is null in older files.
- **Roblox fields:** `roblox_games` gained `creator_id`, `creator_name`, `creator_type`, `genre` and `description`
  (first 500 characters) on Dec 21 2026 for trend scope; they're null in older files.
- **Provenance:** every row keeps its own `source`, a `fetched_at` (snapshot sources) or `created_at` (posts),
  and the URL where there is one. Timestamps are UTC (`timestamp[us, tz=UTC]`).
- **Grain inside one run file** (checked by `python -m trendscope.datacheck`): posts by `id`; YouTube stats/meta
  by `video_id, fetched_at`; Wikipedia pageviews by `date, category, term`; Wikipedia top by `date, article`.
  Same-day re-runs re-collect posts with new scores, so duplicate post ids inside a file are expected
  (warning, not error); `stg_posts` keeps the highest-score copy. Note: a post matched by two categories'
  searches also collapses to one category there.
- **Best-effort:** an API failure must log a warning and land 0 rows, never fail the run
  (`definitions._land` / `_land_many`, [0002](decisions/0002-best-effort-collectors.md)). HTTP goes through
  `ingest/http.py: fetch`, which retries 429/5xx with backoff, returns `None` on 403/404, and sleeps between
  calls. Pagination loops must stop on an empty page or the API's page count, and keep under its hit cap.
- **Backfill:** sources that can look back use `storage.fetch_days(dataset, first_run, normal)` so a missed run
  is refilled from the last saved day. Snapshot sources (YouTube, Steam, Twitch, Roblox, charts) can't: a missed
  day is lost, which is why the daily workflow commits data even when a later step fails.

## Signals (`fct_term_signals`)

One row per `signal_date, source, category, term` with `value` and `docs` (dbt test
`assert_term_signals_unique_grain`). `docs` is non-null only for post sources (distinct authors), which is how
scoring tells text from level series. `texts` is the number of distinct texts behind those authors (null where
the source has no text), so copied posts can be told from independent ones. The meaning of `value` per source is in
[scoring-methodology.md](scoring-methodology.md#pipeline).

## Marts (`data/marts/`)

Small Parquet files the dashboard reads (`app/streamlit_app.py: load`), written by `storage.write_mart` and
committed by the daily run. The app must tolerate a missing mart or column (older marts lack newer columns:
the leaderboard written on Dec 17 has no `evidence`/`format`). `datacheck` lists the marts the app loads and the
leaderboard columns it needs.

## Adding or changing a dataset: touch points

A source that lands posts (`id, source, category, channel, created_at, title, body, score, num_comments, url`):

1. `trendscope/ingest/<source>.py` with `ingest(...) -> DataFrame` built by `storage.posts_frame`; ids prefixed
   with the source (`hn_…`, `bsky_…`).
2. `storage.SCHEMAS[<dataset>] = _POST`.
3. A `@dg.asset(key_prefix="raw", group_name="ingest")` in `trendscope/definitions.py` using `_land`, and add it
   to `defs` assets.
4. `dbt/models/sources.yml` table entry; add the dataset to the `union all by name` in `stg_posts.sql`, and an
   `author` rule there if the source has accounts.
5. The `accepted_values` list for `stg_posts.source` in `dbt/models/schema.yml` (dbt build fails otherwise).
6. If it's searched by query words: `quality.QUERY_SOURCES`. If it measures demand: `scoring.DEMAND_SOURCES`.
7. Config under `config/sources.yaml`, a test with a recorded API payload (no network in tests; see
   `tests/test_gdelt.py`), README source list.

A level/chart source instead goes through `int_chart_signals` / `int_game_signals` / `int_meme_signals`, plus
`config.CHART_SOURCES` (and `BUZZ_CHART_SOURCES`) and the matching `accepted_values` list.
`health.check` and `datacheck` pick up any dataset in `SCHEMAS` automatically; put rarely-written ones in
`health.SKIP` / `datacheck.NO_GAP_CHECK`.

Verify with `python scripts/harness/verify.py` (auto picks `quick`, `data` and `pipeline` for ingest/dbt changes)
and, for a new source, `--tier e2e`.
