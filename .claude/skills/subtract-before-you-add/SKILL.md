---
name: subtract-before-you-add
description: Check whether TrendScope can reach a goal with what it already has, or by removing something, before adding a source, rule, dependency, setting or abstraction. Use before building anything new, when reviewing a proposal, or when cleaning up.
---

<!-- Based on pstack by Lauren Tan (https://github.com/poteto/plugins, commit 74dd229), changed for TrendScope. MIT license: ../LICENSE.pstack -->

# Subtract before you add

Removing first leaves a smaller base, and often makes the addition unnecessary.

## Before adding
1. **Look for it here.** Is there a source, mart, setting or script that already does this, or does it when switched on?
   Check for built parts that never ran (`source_status`, `source_health`, "not collected yet").
2. **Look for overlap.** Which existing part would the new one duplicate, and can that part be extended?
3. **Look for something to remove** in the same area: a rule that rejects nothing, a source no board term depends on, a
   setting nobody changes.
4. **Put a number on what remains:** terms gained or lost, days, minutes of run time, API calls, lines to maintain.
   If the gain can't be measured, say so.
5. **Build the smallest version** for the case you've seen. No options or guards for cases you haven't.

## Before removing
1. **Measure what it does today:** board terms that depend on it, by name and label; who reads its output (`grep` the
   code, dbt and `app/`); its cost.
2. **Replay without it** on the same days, and read the dropped terms.
3. **Ask Eric** before removing a source, a board rule or a dashboard page.
4. **Keep the past working:** `data/raw/` stays, and frozen baselines must still replay.
5. **Verify** with `prove-it-works`, and remove the leftovers in the same change: config, docs, tests, README.

Unrelated dead weight you notice gets reported, not removed on the side.

## Output
What exists already · what can go · what still needs adding, and its measured value · recommendation.
