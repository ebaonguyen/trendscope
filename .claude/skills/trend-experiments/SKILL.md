---
name: trend-experiments
description: Design, run and read a Trendscope scoring experiment or backtest (z-scores, G2, velocity, spikes, novelty, corroboration, thresholds; hold rate, precision, recall, missed trends, leakage). Use before touching detection logic or config, or whenever a detection change needs evidence.
---

# Trend experiments

Production scoring is the baseline and isn't edited here
([0003](../../../docs/decisions/0003-scoring-baseline-and-gates.md)). Formulas and known weaknesses:
[scoring-methodology.md](../../../docs/scoring-methodology.md). Metrics, sample-size rules and leakage:
[evaluation-guide.md](../../../docs/evaluation-guide.md). Whether the idea is worth testing: `empirical-research`.

## Design
1. **One issue, one hypothesis**, from the known weaknesses or a new observation with an example term and day.
2. **Math before code.** The current formula (read it in `trendscope/ml/scoring.py`), the proposed one, the statistical
   failure it fixes, and what it costs in earliness, recall or sample size. Check a zero baseline, 1-2 collected
   days, watchlist sources (no `docs`), Google Trends' 0-100 scale and very large counts.
3. **Write the spec** in `experiments/specs/<id>.yaml` (copy `example_g2_gate.yaml`). Set `primary_metric` and
   `guardrails` before running. Several strengths of one idea are variants of one spec.
   - Settings only: a `detection:` overlay.
   - New logic: `scores_transform: experiments.variants.<module>:<function>`, a function
     `(scores, sig_upto_as_of, as_of, cfg) -> scores`. It may add columns, filter or rescore, and must use only
     `sig_upto_as_of`. Leaderboard gates still apply after it.
   - Respect each source's window (`cfg["source_overrides"][src]["recent_days"]`; Google Trends uses 7). If the
     hypothesis says "3 days", state in the spec how 7-day sources are treated: it changes the results.
4. **Unit-test a transform** on a tiny frame: one case where it acts, one where it must not (`tests/test_experiment.py`).

## Run
1. Warehouse newer than the last `data/raw` change? If not, `cd dbt && dbt build --quiet`.
2. Range: at least 14 days, ending 8+ days ago so every day's `held` is judged. Reference range: 2026-11-24..2026-12-16.
3. Reuse `experiments/runs/<id>/metrics.json` when the spec, `meta.data_key` and `meta.git` match.
4. `python -m trendscope.ml.experiment SPEC` (cached; leaderboard-only variants take seconds). Production alone:
   `python -m trendscope.ml.backtest --start S --end E --out /tmp/bt.csv` (~3 min).
5. Scoring code changed against the branch base: `python scripts/harness/verify.py --tier regress`.
6. `--mlflow` only when someone wants to browse runs; `experiments/runs/<id>/` is the record.

## Read, in this order
1. The header's `data` and `code` match anything you compare with, or the comparison is invalid.
2. n behind every rate, against the guide's noise thresholds.
3. The primary metric, then each guardrail. A win that breaks a guardrail isn't a win.
4. `hold_first_half` vs `hold_second_half`: a change that flips sign between halves is unproven.
5. Real terms dropped and noise terms added, then the unlabelled added and dropped terms yourself. Generic words are
   false positives even without a label.
6. Categories and sources that got worse.
7. Leakage: did the variant read only its own frame? Are the labels in-sample? Were blocklist lines added after seeing
   the terms?

## Report
Hypothesis · range, data and code ids · primary metric and guardrails per variant with n · real terms missed and noise
added · what got worse · leakage · adopt, reject or needs data, with confidence · what wasn't measured. Never recommend on
flag count or hold rate alone.

## Known here
- Post sources have counts: prefer count models (G2, Poisson, shrunk rate ratios) over z on shares. Level sources don't:
  use robust z (median/MAD).
- Days above baseline and spike share target the same failure. Test both, keep one.
- FDR needs a p-value per series (G2 → χ²₁ survival; robust z → normal tail), applied per day across all series.
- Corroboration counts independent families, not sources.
- Don't tune per-category thresholds on fewer than 15 judged flags per category.

Moving a variant into production needs Eric's approval and is separate work, checked with `--tier regress`. No AI calls or
paid services inside scoring.
