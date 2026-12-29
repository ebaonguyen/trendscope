# Judging a new data source

Read `config/sources.yaml` and the README source list first, so you know what's covered. Cite an official page for each
point. A couple of documented sample calls at most; don't collect data.

1. **Access** (no permitted, free route means stop here): key, OAuth or none; approval process; cost, which must be
   free; rate limits and daily quota; terms for storing and publishing derived data; whether GitHub Actions' servers
   are blocked.
2. **Data:** demand (searching, buying, playing) or buzz (talking); granularity, fields and categories; whether it can
   backfill or is snapshot-only.
3. **Stability:** official or undocumented endpoint; deprecation history.
4. **Bias:** who uses it (region, age, niche); bots, spam and ranking manipulation.
5. **Unique value:** which current sources overlap; what kind of trend it would catch earlier.
6. **Effort:** the closest existing collector (`ingest/hackernews.py`, `charts.py`, `steam.py`), the touch points in
   `docs/data-contracts.md`, and its run time in the daily job.

Answer go, no-go or trial, with the six points, the expected value and the risks. After Eric approves, build it with
`trendscope-data-engineering`.
