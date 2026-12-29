---
name: project-goals
description: Check whether a TrendScope change, idea or result moves a goal that matters - precision, recall, lead time, corroboration, classification, reliability, data quality, dashboard usefulness - against measured baselines. Use when prioritizing work, choosing an experiment's metric, or judging whether a gain is real.
---

# Project goals

Metrics, baselines, targets and noise bars are in
[docs/goals/project-goals.md](../../../docs/goals/project-goals.md). Metric definitions are in
[docs/evaluation-guide.md](../../../docs/evaluation-guide.md).

## Before the work
1. Name the one goal it should move, its metric and today's baseline. If no goal moves, say so and recommend not
   doing it.
2. Check that the metric can see the change: is n large enough to clear the noise bar? If not, the first job is
   data or labels, not the change.
3. Name the guardrails: the metrics that must not get worse.
4. If the baseline is older than the last scoring, source or label change, measure it again first.

## After the work
1. Same days, same data, both versions. Report the change with n, and whether it clears the noise bar.
2. Say *established* or *proposed* for every metric you quote, and *in-sample* when the rule was written after
   seeing the labels.
3. If it landed, update the baseline with its date and commit.

## Don't
- Invent a target. "None yet, because ..." is a valid entry.
- Count flags, terms, sources or features as progress.
- Change a target in the change that is being judged by it.
