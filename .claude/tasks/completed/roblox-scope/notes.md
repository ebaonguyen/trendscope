# roblox-scope: handoff notes

Built `trendscope/ml/scope.py` (trend scope classifier, Dagster asset `trend_scope`, marts `trend_scope*`),
`app/scope_page.py` ("Roblox & scope" page), Roblox collector fields (creator, genre, description), docs in
`docs/trend-scope.md`, evaluation in `experiments/runs/trend_scope_2026_12/report.md`.

Completion evidence (Dec 21 2026):
- `ruff check .` clean; `pytest -q` 155 passed, 2 skipped (24 in tests/test_scope.py)
- verify: quick/pipeline/e2e pass; regress CHANGED, the same deltas as PR 23 (scope doesn't touch scoring);
  datacheck crashes identically without these files (pre-existing)
- Production scoring untouched: no edits to ml/scoring.py, score.py, quality.py or `detection:` config

Open: roblox.com not reachable from the build container, so the new API fields are unverified until the next
daily run. No scope hand labels yet, so no accuracy figure.

## Completion report
- Changed: trendscope/ml/scope.py (new), app/scope_page.py (new), app/streamlit_app.py, trendscope/definitions.py,
  trendscope/ingest/roblox.py, trendscope/storage.py, dbt stg_roblox_games + sources.yml, config/sources.yaml `scope:`,
  docs, tests/test_scope.py, tests/test_games.py, experiments/runs/trend_scope_2026_12/
- Tested (command -> result): ruff check . -> clean; pytest -q -> 155 passed, 2 skipped; verify.py -> quick, pipeline, e2e pass
- Failed: verify regress CHANGED (same deltas as PR 23, from its scoring changes); datacheck crashes (pre-existing)
- Not tested (and why): live Roblox games API fields (host blocked in this container)
- Risks: short Roblox history (from Dec 16); creators unknown until collected; everyday-word topics can't be confirmed
- Human approval needed: using scope to filter the main leaderboard would need owner approval (decision 0003); not done
