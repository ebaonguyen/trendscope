# 0005. Claude Code harness: knowledge in skills, checks in scripts, few agents

- **Date:** 2026-12-18
- **Status:** accepted
- **Revisit:** yes, after a month of use (check `docs/failures.md` and task receipts)

## Context and problem
Claude Code sessions here are often cloud sessions that start cold. They need project rules, a way to resume
work, and checks that don't depend on the model saying "it works".

## Options considered
1. One long CLAUDE.md with everything.
2. A custom orchestration layer (task queue, tracing backend).
3. Claude Code's own pieces: short CLAUDE.md, skills loaded on demand, a few subagents, settings permissions,
   hooks, plus small scripts for verification and task state.

## Decision
Option 3. Determinism lives in scripts (`trendscope.datacheck`, `scripts/harness/verify.py`, `task.py`,
`trendscope.ml.experiment`) and hooks; procedures in skills; agents only where independent context pays off.
Skills were added only after testing them against real tasks (`docs/harness.md#skill-evaluation`).

## Consequences
- Hooks run on every session; they must stay fast and never block unrelated work.
- Task state is committed with the branch so a new session can resume; it's small Markdown/JSON.
