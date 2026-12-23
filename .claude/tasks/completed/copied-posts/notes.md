# copied-posts notes

Findings, failed attempts and the handoff. Keep it short: evidence and decisions, not a transcript.

## Findings
<!-- claim — evidence (command, file:line, experiment run dir) -->

- 10 of 14 labelled-noise terms are copied posts (text_share <= 0.32); real terms >= 0.62 - audit replay
- precision 0.667 -> 0.875 raw, 0.743 -> 0.867 after merge_fragments; real terms unchanged - experiments/runs/copied_posts_2026_12/
- count-based growth (lower bound of the rate ratio) alone: 0.700; per-category history fix alone: 0.667 (audit simulation)

## Failed attempts
<!-- what was tried — why it failed — what that rules out -->

## Handoff
- **Goal:** see task.yaml
- **Done:** check built, tested, switched on in config; PR opened for the owner to merge
- **Not done / next exact step:** one row per story (YouTube film trailers fill the board), then per-category history
- **Known problems:** memes_internet has no flags left in the replay; rank AUC still about 0.5
- **Relevant files:** ml/quality.py flag_copied_posts, features.py copy_key, label_sheet.py

## Completion report
<!-- filled before task.py close -->
- Changed: copied-post check, `texts` signal, ranking metrics, missed-trend label sheet
- Tested (command -> result): verify quick/pipeline/e2e/regress; see validation.md
- Failed: datacheck, if it still crashes as on main (see receipt)
- Not tested (and why): live YouTube scoring (needs one more day of data)
- Risks: formats that spread by copying are rejected from the board
- Human approval needed: merge (production scoring change)
