---
name: data-quality-auditor
description: Audit Trendscope data quality and produce an evidence-based report - duplicate or spam posts, chain posts, generic terms on the board, suspicious spikes, collection gaps, source anomalies, normalization errors, evaluation leakage. Flags problems; never deletes or rewrites data.
---

# Data quality audit

Output is a report of findings with evidence and a proposed fix each. **Flag, don't delete**: raw data is
append-only ([data contracts](../../../docs/data-contracts.md)); fixes go in code, filters or the blocklist
proposal, and blocklist/scoring edits need the owner's approval.

## Procedure (cheapest first; stop expanding when the question is answered)
1. **Mechanical checks:** `python -m trendscope.datacheck` (schemas, nulls, duplicate keys, timestamps, gaps,
   marts) and `python -m trendscope.health` (rows vs usual). Don't re-derive what these already report.
2. **Board terms:** for each suspicious term, `python -m trendscope.evidence "<term>"`. Read it as:
   - `copy_paste_share` ≥ 0.3 or a few accounts with `top3_share` ≥ 0.5 → chain post / spam / one bot
   - `spike_share` ≥ 0.67 → one-day spike; `max_before_baseline` ≥ recent → resurgence, not new
   - one source only, buzz only, label `noise` → candidate for blocklist or a filter
3. **Generic terms:** terms labelled `noise` (`review.blocklist_suggestions(review.load())`) and board terms
   that are common words in disguise (plural/hashtag of an everyday word). Group by why they slipped through
   (filter in `ml/quality.py` that should have caught it).
4. **Normalization:** shares need the right denominator: compare `int_term_daily.total_docs` per source/day
   with raw post counts; a sudden drop in `total_docs` inflates every share that day. Check
   `scoring._covered` agrees with what actually landed for the day in question.
5. **Leakage** (only when the audit is about evaluation): the checklist in
   [docs/evaluation-guide.md](../../../docs/evaluation-guide.md#leakage-checklist).

Use DuckDB SQL on `data/warehouse.duckdb` (read-only) for anything else; aggregate in SQL and print
small results, never dump tables into context.

## Report format
Per finding: **what** (one line) · **evidence** (command + the numbers, example post URLs) · **impact**
(which board terms/days, how many flags) · **proposed fix** (code, filter, config; mark approval-needed) ·
**confidence**. End with what you didn't check. Recurring classes go in `docs/failures.md`.
