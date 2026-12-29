---
name: show-me-your-work
description: Keep an auditable Markdown work log for substantial TrendScope work - objective, hypothesis, evidence, alternatives, changes, actual test results, failures and open uncertainty. Use for experiments, scoring or source decisions, root-cause investigations, multi-step or unattended work.
---

<!-- Based on pstack by Lauren Tan (https://github.com/poteto/plugins, commit 74dd229), changed for TrendScope. MIT license: ../LICENSE.pstack -->

# Show me your work

A reader should be able to see what was decided, why and on what evidence without rerunning it or reading the chat.

## When
Write a log when the work changes what the board shows, decides for or against something, investigates a failure, or runs
without Eric watching. Skip it for small fixes: the commit message is enough.

## How
1. Copy `docs/agent-work/logs/_template.md` to `docs/agent-work/logs/YYYY-MM-DD-<slug>.md` when the work starts.
2. Fill *Objective*, *Initial state* and *Hypothesis* before gathering evidence.
3. Add evidence, choices and failures as they happen. A wrong turn stays in, with what it ruled out.
4. Point to proof (`file:line`, commit, run folder, command and result) instead of describing it.
5. Commit the log with the work, and link it from the pull request.

Use plain words, and keep it to about a page. Write "none" in a section that doesn't apply; don't delete it.

## Honesty rules
- Only list checks that ran, with the result they gave. A planned check goes under *Remaining uncertainty*.
- Numbers come from output you can point to, with n and the date range.
- Never rewrite an earlier conclusion. Add what changed and why.

## Before handing back
Read the log against the diff and the command output. Every claim resolves, every abandoned approach is there, and
padding is gone. For a production scoring change or an unattended run, also have the `qa-engineer` agent check the log
against the repo, and add what it found.

## With the other records
- `.claude/tasks/<id>/`: state for resuming. Its `notes.md` links to the log instead of repeating it.
- `experiments/runs/<id>/`: an experiment's numbers. The log links to them.
- `docs/decisions/`: lasting decisions, written once Eric has agreed.
