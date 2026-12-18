# 0004. Backtest judges flags by persistence plus hand labels

- **Date:** 2026-12-18 (recorded; `held` predates this record)
- **Status:** accepted
- **Revisit:** yes, once 100+ terms are labelled or an external "mainstream date" source exists

## Context and problem
There is no ground truth for "emerging trend". Labels in `data/review/leaderboard_review.csv` are few
(76 marked on Dec 18) and only cover terms we flagged.

## Decision
Primary automatic metric: `held` (rose ≥ 25%, kept ≥ half the rise over the next 7 days, on collected days).
Ground-truth metrics: precision and recall over labelled terms, always reported with n. Lead time is
measured internally (days from first flag to the series' peak, since #21), not against an external date.

## Consequences
- Fast-peaking memes look like failures under `held`; compare categories, not just the total.
- `held` can be gamed by flagging only slow, steady terms: guardrails (board size, recall on labels) are required.
