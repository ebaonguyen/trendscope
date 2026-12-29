---
name: fix-root-causes
description: Diagnose why something in TrendScope is wrong before fixing it - a false positive, extreme score, spam, missing data, failed run or crash - and fix the mechanism, not the example. Use for bugs, data quality audits, recurring noise on the board, odd numbers, source failures, and any urge to add a word to the blocklist.
---

<!-- Based on pstack by Lauren Tan (https://github.com/poteto/plugins, commit 74dd229), changed for TrendScope. MIT license: ../LICENSE.pstack -->

# Fix root causes

A fix for one example leaves the cause in place and makes the next one harder to see.

## Steps
1. **Reproduce it** on real data. If you can't, you can't show that it's fixed. If it's already fixed, say so.
2. **Trace it** and find the first stage where the value is wrong. For a term, start with
   `python -m trendscope.evidence "<term>"`:
   `data/raw` → `stg_*` → `int_post_terms` / `int_term_daily` → `fct_term_signals` → `clean_signals` →
   `score_series` → rejections → `leaderboard` → marts → dashboard. For a run, use the step times in the Actions log.
3. **Ask why until the answer is a mechanism.** "ruby is noise" is an example. "A fixed +1 in the growth ratio is worth
   1/28 of an account on YouTube" is a mechanism.
4. **Test the cause.** Write down what else must be true if you're right, then check it. Keep a rival explanation
   until the data rules it out.
5. **Count the class.** How many other terms, days or sources have the same cause? Look for the pattern elsewhere in the
   code. One case may not deserve a rule.
6. **Fix it at that stage**, with the smallest change that removes the cause.
7. **Show that it generalizes** on cases you didn't use for the diagnosis, and that real trends survive
   (`prove-it-works`). Add a regression test. If it can recur, add a row to `docs/failures.md`.

## Reading the data
- Start with `python -m trendscope.datacheck` and `python -m trendscope.health`; don't redo what they report.
- In a term's evidence: `copy_paste_share` ≥ 0.3, or a few accounts with `top3_share` ≥ 0.5, means a chain post, spam or
  a bot. `spike_share` ≥ 0.67 is a one-day spike. `max_before_baseline` at or above the recent level is a resurgence.
- Shares need the right denominator: a sudden drop in `int_term_daily.total_docs` inflates every share that day. Check
  that `scoring._covered` agrees with what landed.
- If the question is about evaluation, use the [leakage checklist](../../../docs/evaluation-guide.md#leakage-checklist).
- Query `data/warehouse.duckdb` read-only and aggregate in SQL.

For an audit, report each finding as what · evidence · which terms and days it affects · proposed fix · confidence, then
what you didn't check. Flag bad data; never delete it.

## Not a fix
- A blocklist or phrase entry, unless you show that no general rule separates the term.
- A guard, cap or `try` that hides a bad value. Exception: collectors log errors and land 0 rows on purpose
  ([0002](../../../docs/decisions/0002-best-effort-collectors.md)). Keep that, and still find out why it was 0.
- Raising a threshold until the example disappears.
- Editing anything in `data/`.

If it worked before and the code didn't change, suspect state first: the warehouse (`dbt build`), the dbt manifest
(`dbt parse`), `.cache/experiments/`, an API that changed.

If the cause is in production scoring, stop at the diagnosis and propose an experiment.
