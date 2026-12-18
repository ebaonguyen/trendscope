# 0003. Production scoring is the baseline; changes go through experiments

- **Date:** 2026-12-18
- **Status:** accepted
- **Revisit:** no (the process); the formulas themselves are revisited through it

## Context and problem
Scoring (`trendscope/ml/scoring.py`, `score.py`, `quality.py`, `config/sources.yaml: detection`) decides what
the dashboard shows. Past changes were tuned by eye; the scoring audit found real weaknesses
(docs/scoring-methodology.md) but each proposed fix trades earliness, stability and precision differently.

## Options considered
1. Edit production and compare boards by eye.
2. Branch per idea and run `ml.backtest` before/after by hand.
3. Variants as config overlays or score transforms in `experiments/`, replayed next to production by
   `trendscope.ml.experiment` on the same days and data.

## Decision
Option 3. Production code stays untouched while researching; a spec names the hypothesis, primary metric and
guardrails before running. Promotion to production is a separate, approved change, checked with
`verify.py --tier regress` against the branch base.

## Reasoning
Same-run comparisons remove day/data/code drift; the score cache makes variant runs cheap (leaderboard-only
variants re-run in seconds instead of ~3 min); reports are committed, so results are reproducible and reviewable.

## Consequences
- Edits to production scoring files prompt for approval (`.claude/settings.json` ask rules).
- A variant that needs new per-series features computes them in its transform from the signals ≤ as_of.
