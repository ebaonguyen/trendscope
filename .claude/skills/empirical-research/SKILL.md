---
name: empirical-research
description: Evaluate an idea before building it - a new data source, algorithm, filter, model, library or feature request for TrendScope - and return a recommendation with evidence and limits. Use for "should we", "is it worth", "what about adding", or comparing alternatives.
---

# Empirical research

Produces a recommendation. It never edits production code, config or data.

## Steps
1. **Problem.** Restate the request as a problem with evidence that it exists today: real terms, counts, a log
   line. Older reports may be out of date, so check. If it's gone, stop and say so.
2. **Hypothesis.** "Doing X changes metric Y by Z because ..." plus the result that would prove it wrong.
   Take Y and its noise bar from `project-goals`.
3. **What exists.** Search `experiments/runs/`, `docs/decisions/`, `docs/scoring-methodology.md` (known weaknesses),
   open pull requests and removed sources in `git log`. The idea may have been tried.
4. **Alternatives.** At least doing nothing, using what's already here (`subtract-before-you-add`), and one other.
5. **Evidence, cheapest first.** Existing results, then a replay on data we have, then a small sample, then outside
   research. Go to primary sources (official docs, terms, papers) and open them: a search snippet isn't a source.
6. **Judge** the options with `design-principles`.
7. **Recommend.**

**For a new source, check access and terms before anything else.** No permitted, free route means stop there.

For the mechanics: scoring ideas use `trend-detection-research` and `trend-backtesting`; a source's access, terms
and quotas follow the rubric in `.claude/agents/source-researcher.md`.

## Label every claim
- **Measured:** a command or file here shows it.
- **External:** a primary source says it, with the link.
- **Assumed:** believed but unchecked, with how to check it.
- **Speculation:** a guess. It can't support a recommendation by itself.

## Output
Adopt, reject, or not yet (and what would change that) · the deciding evidence with n · alternatives and why they
lost · limits · approval needed. "Not yet, because it can't be measured" is a complete answer.
