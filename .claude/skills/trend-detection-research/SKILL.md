---
name: trend-detection-research
description: Research or propose a change to Trendscope trend scoring (z-scores, G2, velocity, spikes, consistency, novelty, resurgence, corroboration, FDR, category thresholds). Use before touching detection logic or config; produces an experiment, not a production edit.
---

# Trend detection research

Production scoring is the baseline and is not edited during research
([decision 0003](../../../docs/decisions/0003-scoring-baseline-and-gates.md)). Formulas and the known-issue
backlog: [docs/scoring-methodology.md](../../../docs/scoring-methodology.md). Read the formula you're changing
in the code too (`trendscope/ml/scoring.py`), not just the doc.

## Procedure
1. **Pick one issue** from the backlog table (or a new, specific observation with an example term and day).
   One hypothesis per experiment.
2. **Write the math before the code.** State: the current formula, the proposed one, what statistical failure
   the change fixes (e.g. "z compares a 3-day mean to single-day spread, so one 9× day gives z ≈ 3"), and what
   it costs (earliness, recall, sample size). Check edge cases: zero baseline, 1-2 collected days, watchlist
   sources (no `docs`), Google Trends 0-100 scaling, very large counts.
3. **Express the variant** in a spec under `experiments/specs/<id>.yaml` (copy `example_g2_gate.yaml`):
   - config-only → a `detection:` overlay (thresholds, windows, `source_overrides`);
   - new logic → `scores_transform: experiments.variants.<module>:<function>`, a function
     `(scores, sig_upto_as_of, as_of, cfg) -> scores` in `experiments/variants/` (importable as is, no
     PYTHONPATH tricks). It may add columns, filter or rescore rows; it must use only `sig_upto_as_of` (no
     future data). Leaderboard gates still apply after it. `scores` has one row per series with
     `baseline_mean`, `baseline_std`, `recent_mean`, `g2`, ... (see `score_series`).
   - Respect each source's own window: `cfg["source_overrides"][src]["recent_days"]` (Google Trends uses 7). If the
     hypothesis says "3 days", state in the spec how you treat 7-day sources; that choice changes results.
   - One idea, several strengths: put them all in one spec as variants (e.g. 2-of-3 and 3-of-3).
   - Put the primary metric and guardrails in the spec before running (see the trend-backtesting skill).
4. **Unit-test the transform** on a tiny synthetic frame (pattern: `tests/test_experiment.py`): one case where
   it should act, one where it must not. Run `pytest -q tests/test_experiment.py` and `ruff check experiments tests`.
5. **Run** `python -m trendscope.ml.experiment experiments/specs/<id>.yaml` and interpret it with the
   trend-backtesting skill. Several thresholds of one idea go in one spec as several variants.
6. **Write the recommendation** in the task's notes.md: adopt / reject / needs more data, with the numbers and
   n, the added/dropped terms that drove the difference, and the categories that got worse.

## Method notes (what's already known here)
- Post sources have counts: prefer count models (G2, Poisson/binomial tests, shrunk rate ratios) over z on
  shares. Watchlist/level sources don't: use robust z (median/MAD) there.
- Daily consistency (days above b̄ + s_b in R) and spike share (max day ÷ window sum) target the same failure;
  test both, keep one.
- FDR (Benjamini-Hochberg) needs a p-value per series: G2 → χ²₁ survival; robust z → normal tail. Apply it per
  day across all tested series, not per source.
- Corroboration should count independent families (social, video, search, reading, news, behavior), not sources.
- Category groups (memes vs products) have different lifecycles; don't tune per-category thresholds on < 15
  judged flags per category.

## Boundaries
Proposing a production change is fine; making it needs approval and a separate task: implement in
`scoring.py`, keep the old path selectable while comparing, run `python scripts/harness/verify.py --tier regress`.
No AI/LLM calls or paid services inside scoring.
