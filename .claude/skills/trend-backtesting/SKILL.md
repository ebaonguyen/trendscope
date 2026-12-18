---
name: trend-backtesting
description: Run, compare or interpret Trendscope backtests and scoring experiments (hold rate, precision and recall on labels, false positives, missed trends, per-category and per-source results, leakage, MLflow). Use whenever a detection change needs evidence.
---

# Trend backtesting

Metric definitions, sample-size rules and the leakage checklist are in
[docs/evaluation-guide.md](../../../docs/evaluation-guide.md). This file is the procedure.

## Run
1. Warehouse current? `data/warehouse.duckdb` newer than the last `data/raw` change, else `cd dbt && dbt build --quiet`.
2. Range: ≥ 14 days, end ≤ yesterday − 7 so every day's `held` is judged. Reference range: 2026-11-24..2026-12-16.
3. Reuse before running: if `experiments/runs/<id>/metrics.json` exists with the same spec, `meta.data_key` and
   `meta.git`, read it instead.
4. Write a spec (copy `experiments/specs/example_g2_gate.yaml`), with `primary_metric` and `guardrails` set before
   running; all thresholds of one question as variants of one spec. Run
   `python -m trendscope.ml.experiment SPEC` (scores cached; leaderboard-only variants take seconds).
   Plain production replay: `python -m trendscope.ml.backtest --start S --end E --out /tmp/bt.csv` (~3 min).
5. Scoring *code* changed vs the branch base: `python scripts/harness/verify.py --tier regress`.
6. `--mlflow` only when someone wants to browse runs; `experiments/runs/<id>/` is the record.

## Read the report (in this order)
1. Header `data`/`code` match anything you compare with, or the comparison is invalid.
2. n behind every rate (`held_judged`, `labelled`, per-category n); apply the guide's noise thresholds.
3. Primary metric, then each guardrail. A primary win that breaks a guardrail is not a win.
4. `hold_first_half` vs `hold_second_half`: a change whose sign flips between halves is unproven.
5. Per variant: "labelled real but dropped" (missed trends) and "added ... labelled noise" (false positives),
   then skim the unlabelled added/dropped terms yourself: generic words are false positives even unlabelled.
6. Per-category / per-source rows where it got worse.
7. Leakage: variant reads only the frame it's given (data known on as_of)? Labels in-sample? Blocklist
   edits made after seeing the terms? Say so.

## Report
Hypothesis → range, data and code ids → primary + guardrails for each variant with n → missed real / added
noise terms → categories that got worse → leakage notes → recommendation with confidence. State what wasn't
measured (lead time vs the outside world, recall on unlabelled terms). Never recommend on flag count or hold rate alone.
