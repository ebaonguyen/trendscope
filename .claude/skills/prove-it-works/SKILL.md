---
name: prove-it-works
description: Verify a finished TrendScope change against real output before calling it done - run it, read the rows, compare before and after, check edge cases and regressions. Use after any code, config, dbt or dashboard change, and before claiming something is fixed, improved or working.
---

<!-- Based on pstack by Lauren Tan (https://github.com/poteto/plugins, commit 74dd229), changed for TrendScope. MIT license: ../LICENSE.pstack -->

# Prove it works

Check the real thing directly. Passing tests, a clean diff, a green run or an agent's summary are not the outcome.

## Steps
1. **Say what would be true if it worked**, as something you can observe: a row, a value, a rendered page.
2. **Capture before.** Save the current output first, or replay it from the base commit.
3. **Run the scripted checks:** `python scripts/harness/verify.py` (picks tiers from the diff).
4. **Exercise the changed path and read its output:**

| Changed | Look at |
|---|---|
| Collector | rows landed and distinct terms or items against how many were asked for. A failed source lands 0 rows and the run stays green |
| dbt or schema | the changed column in the warehouse, on real data |
| Scoring or filters | `verify.py --tier regress`: every added and dropped term by name, with labels |
| Classification | the rows that changed label, read one by one |
| Dashboard | the rendered page; `verify.py` doesn't render it |

5. **Edge cases:** empty input, a missing day, a source still warming up, a brand-new term, a zero baseline.
6. **Regressions:** compare guardrail metrics from `project-goals`, and one thing that should not have changed.
7. **Leave it reproducible:** the exact command, data range and commit. Prefer a small script over a one-time look.

When a check fails, suspect the way you measured before the system, then use `fix-root-causes`.

## What you may claim
- "Works": you saw the outcome in step 1. "Improved": it clears the noise bar, on the same days and data.
- "Tests pass": exactly that and no more.
- Anything you couldn't check goes under *not tested*, with the reason. In-sample label results are called in-sample.
- For delegated work, inspect the diff and the output yourself.
