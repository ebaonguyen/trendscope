---
name: design-principles
description: Judge a TrendScope design choice against the project's principles and settle conflicts between them (early vs certain, precision vs recall, coverage vs simplicity). Use when choosing between approaches, proposing a scoring rule, filter, source or dashboard change, or when two goals pull apart.
---

# Design principles

The principles, their evidence and the conflict order are in
[docs/principles/design-principles.md](../../../docs/principles/design-principles.md). Read it first; this file is
how to apply it.

## Steps
1. State the choice in one sentence, with "do nothing" as one of the options.
2. Pick the two or three principles that separate the options. If a principle supports every option equally, leave
   it out. Naming all nine means the choice isn't understood yet.
3. For each option, say what it does to those principles, with a number or an example term where there is one.
4. If they disagree, use the conflict order and the table of common cases. Name the principle that won and what
   was given up.
5. Check the approval list in `CLAUDE.md`. A principle never replaces an approval.

## Output
Decision · the principle that settled it · what it costs · what evidence would reverse it.

## Limits
- Principles choose between options that work. Whether something works is a measurement
  (`empirical-research`, `prove-it-works`).
- If the document can't settle a real choice, don't stretch a principle to fit. Bring Eric the choice with a
  recommendation, and propose the missing line for the document.
