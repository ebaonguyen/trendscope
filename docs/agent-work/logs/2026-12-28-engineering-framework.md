# Build the engineering framework

- **Date:** 2026-12-28 · **Status:** done, waiting for Eric's review · **PR or commit:** branch `claude/project-thread-nqfja5` · **Task:** none
- **Skills used:** all seven, on the decisions in [framework-evaluation.md](../framework-evaluation.md)

## Objective
Give this repo seven skills that work as one system for deciding, checking and recording engineering work, and test
them on real decisions. Eric decides whether to adopt them.

## Initial state
Commit `fefb13f`. Five procedure skills, an experiment runner, a verification script and task folders existed. There was no
written statement of principles, no measured goals, and no common record of why a decision was made.

## Hypothesis
The skills would settle real decisions with evidence already in the repo. It would be wrong if they gave vague answers, or
the same answer for every case.

## Evidence

| Claim | Kind | Source |
|---|---|---|
| Baselines in project-goals | measured | `experiments/runs/framework_eval_2026_12/`, `ml.backtest` Nov 24 - Dec 20 |
| Dec 23 data lost to the 45-minute limit; GDELT takes 35-39 minutes | measured | Actions logs, runs of Dec 22-27; no Dec 23 files in `data/raw/youtube_posts` or `roblox_games` |
| `datacheck` crashes on list columns | measured | `python -m trendscope.datacheck` -> TypeError at `datacheck.py:89` |
| TikTok Research API eligibility | external | developers.tiktok.com, stored copy from October 2026 |
| Ranking candidate failed its blind test | recorded earlier | commit `56d5f21`; not rerun |

## Alternatives considered
- Copy the four pstack skills unchanged: rejected, they refer to Cursor paths and skills that don't exist here.
- Keep pstack's TSV decision log: replaced by the Markdown log Eric asked for.
- Merge the seven into the existing five skills: rejected, those say how to do a task and these say whether to.

## Changes
Seven skills and the pstack license in `.claude/skills/`; `docs/principles/`, `docs/goals/`, `docs/agent-work/`;
`CLAUDE.md` and `docs/harness.md`; the evaluation script and its output. No production code, config or data.

## Tests and results
| Check | Before | After |
|---|---|---|
| `python scripts/harness/verify.py` | not run | quick tier passes: ruff clean, 194 tests |
| `pytest -q` | 194 passed, 2 skipped | 194 passed |
| `dbt build` (real data) | 40 of 40 pass | not rerun, nothing under `dbt/` changed |
| `python -m trendscope.datacheck` | crashes | still crashes, not touched |
| Skill frontmatter and relative links | - | 12 skills parse, 0 broken links |

## Failures and limitations
- The first version of the growth variant recomputed whole scores and changed Google Trends terms too, because support
  is scaled within a batch. It wrongly showed one term dropped. The corrected variant changes only the growth part, and
  drops none.
- `experiments/runs/ranking_2026_12/validate.py` didn't run: it needs cached scores this checkout doesn't have.
- The evidence was gathered before the skills were written, so the evaluation isn't a blind test of them.
- A fresh Claude Code session lists all seven skills. Whether it picks the right ones for a task wasn't tested.

## Reasoning
Each of the six decisions rests on a measurement, and five of them are reasons not to build something. The most useful
result, the lost day, came from the audit and not from a skill.

## Remaining uncertainty
Whether another session applies the skills the same way. Whether the principles match what Eric wants: they were inferred
from past decisions.

## Update, 2026-12-29: trimmed the setup
Eric asked whether the setup was excessive and approved the cuts. Five agents became one and twelve skills became ten:
- Removed `algorithm-researcher`, `data-analyst` and `trend-researcher`, which mostly loaded an existing skill. None is
  listed as used in the three completed task records; those don't cover every session.
- Moved `source-researcher`'s checklist into `empirical-research`.
- Merged `trend-detection-research` and `trend-backtesting` into `trend-experiments`.
- Moved `data-quality-auditor`'s evidence thresholds and report format into `fix-root-causes`.

To review around Jan 12: which skills were used, and whether to keep these logs or the task folders.
