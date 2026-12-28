# meme-candidates notes

## Findings
- Leaderboard unchanged: replay Dec 2-15 gives 77 flags and 34 terms before and after, none added or dropped (`verify.py --tier regress`).
- 26-day replay: 15 candidate rows, 9 topics, mostly events, games and media (`experiments/runs/meme_candidates_2026_12/report.md`).
- Boom Clap misses the rise test (G2 8.4 and 9.0 against 10.83, 5-6 days of history) and is listed with that reason.
- datacheck: 0 errors, 14 warnings on the committed data. It crashed before.

## Failed attempts
- Grouping boilerplate with everything else: "gaming shorts" led the topic and hid Boom Clap. Grouped apart now.
- Loosening the rise test to G2 6.63: adds "bete", "doesn t", "meesho". Not adopted.

## Handoff
- **Goal:** see task.yaml
- **Done:** candidate step, tests, docs, replay, datacheck repair and daily report-only step.
- **Not done / next exact step:** owner labels candidates and rejections; then test breadth and version limits on unseen days.
- **Known problems:** no labels, so accuracy is unknown; YouTube has only 7 days of history on Dec 22.
- **Relevant files:** `trendscope/ml/memes.py`, `docs/meme-candidates.md`

## Completion report
- Changed: new meme candidate step and marts, datacheck fix, daily report-only data check, docs.
- Tested (command -> result): `verify.py` quick (177 passed), data (0 errors), pipeline, e2e, regress (identical) -> all pass.
- Failed: nothing outstanding.
- Not tested (and why): the GitHub workflow step itself, which only runs on GitHub after merge.
- Risks: rules were adjusted while looking at Dec 17-22; a failure in the new step would mark the daily run failed, though data is still committed.
- Human approval needed: merge.
