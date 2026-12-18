# harness-foundation notes

Findings, failed attempts and the handoff. Keep it short: evidence and decisions, not a transcript.

## Findings
- Experiment baseline == `ml.backtest` on 2026-11-24..12-16 (201 flags, row for row) — `tests/test_experiment.py`, manual CSV compare.
- Score cache: 175 s cold → 6 s warm; fingerprint had to ignore row order and 1e-12 float noise (docs/failures.md).
- datacheck on real data: same-day re-runs duplicate post ids (expected); roblox_games older files lack 3 columns; Dec 17 leaderboard mart lacks evidence/format.
- G2 example spec: lowering min_g2 to 6.63 drops hold rate 0.362 → 0.323 and adds 17 terms (2 labelled real, 2 noise) — experiments/runs/example_g2_gate.
- Skill evaluation: docs/harness.md#skill-evaluation.

## Failed attempts
- `claude -p` discoverability check: container isn't signed in and the folder isn't trusted, so it only confirmed settings.json parses.

## Handoff
- **Goal:** see task.yaml
- **Done:** everything in expected_outputs.
- **Not done / next exact step:** fix the two backtest leaks (Google Trends snapshots, chain share) — needs approval, touches score.py/dbt.
- **Known problems:** agents/skills discovery not checked in a live interactive session.
- **Relevant files:** docs/harness.md

## Completion report
- Changed: harness files listed in task.yaml; no production code, config or data changed.
- Tested (command -> result): verify.py quick+data+pipeline+e2e -> pass (102 tests); verify.py --tier regress -> identical flags vs 847793e
- Failed: none
- Not tested (and why): live Claude Code discovery of agents/skills and hooks (container not signed in, folder untrusted)
- Risks: Stop hook could nag on trivial config edits (one prompt per stop, never loops)
- Human approval needed: merge of the PR
