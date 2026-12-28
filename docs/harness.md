# Claude Code harness

How Claude Code works on this repo: what each piece is for, where state lives, and what's enforced versus
advised. The design decision is [0005](decisions/0005-claude-code-harness.md).

| Responsibility | Pieces |
|---|---|
| **Brain** (knowledge) | `CLAUDE.md` (always loaded, short) → `docs/*.md` (loaded on demand) → skills in `.claude/skills/` (loaded when a task matches) → agents in `.claude/agents/` (separate context) |
| **Hands** (execution) | project commands (pytest, ruff, dbt, Dagster), `python -m trendscope.datacheck`, `python -m trendscope.evidence`, `python -m trendscope.ml.experiment`, `scripts/harness/verify.py`, `scripts/harness/task.py` |
| **History** (state) | `.claude/tasks/{active,completed}/<id>/`, `docs/decisions/`, `experiments/runs/<id>/`, `docs/failures.md`, git |
| **Verification** | `verify.py` tiers, datacheck, dbt tests, the experiment runner's baseline comparison, `--tier regress` |
| **Control** | `.claude/settings.json` permission rules, hooks in `.claude/hooks/`, agent tool lists, task budgets |

## Task lifecycle

1. **Contract.** For multi-step work: `python scripts/harness/task.py new <id> --kind feature|experiment|audit|source|debug --goal "..."`.
   Fill `task.yaml`: inputs, allowed and prohibited changes, completion criteria, approvals, budget. Small tasks
   (one file, obvious fix) skip this; the user's request is the contract.
2. **Work.** Record what a next session would need, not a transcript:
   `task.py log <id> --phase implement --next "exact next step" --decision "..." --failure "..." --experiment "runs/<id>"`.
   Findings and the handoff go in `notes.md`. A failure logged twice prints STOP: escalate instead of retrying.
3. **Verify.** `python scripts/harness/verify.py --task <id>` records the result in `state.json`.
4. **Close.** Fill the completion report in `notes.md`, then `task.py close <id>`. It refuses when verification
   failed, is missing or is older than the last change (unless `--unverified "why"`) and when the report is
   empty, then writes `receipt.json` (files changed, tests, experiments, retries, decisions, open issues, whether
   human approval is needed) and moves the folder to `completed/`.
5. **Resume.** The SessionStart hook prints active tasks with their phase, next action and last verification, so a
   new session starts from state. Task folders are committed with the branch.

## Verification tiers (`scripts/harness/verify.py`)

| Tier | Runs | When auto picks it | Time |
|---|---|---|---|
| quick | `ruff check .`, `pytest -q` | any `.py` changed | ~10 s |
| data | `python -m trendscope.datacheck` | ingest, storage, definitions, dbt | ~2 s |
| pipeline | `dbt build` on real data, Dagster definitions load | same | ~20 s |
| e2e | CI's synthetic run (seed → dbt → transform_and_score), then dbt re-parse on real data | never (ask for it) | ~2-4 min |
| regress | production backtest at the branch base (temp worktree) vs working tree, same warehouse; metric deltas + added/dropped terms | scoring code, `config/` | ~4 min first, cached after |

Not covered: type checking (the repo has no type annotations policy; adding mypy would be noise today),
live API calls (tests must not make them), dashboard rendering (only import and mart-column checks).

## Experiments

`experiments/specs/<id>.yaml` → `python -m trendscope.ml.experiment` → `experiments/runs/<id>/` (report.md,
metrics.json, flags per variant; committed). Baseline is production as it is and always runs in the same
call. Per-day scores are cached in `.cache/experiments/` keyed by data fingerprint, scoring code and the config
keys that change scores. Measured: a 23-day production replay takes ~175 s cold and ~6 s cached; a variant that
only changes leaderboard settings adds ~1 s. Research code lives in `experiments/variants/`. Metrics and rules:
[evaluation-guide.md](evaluation-guide.md).

## Skills

| Skill | Use for | Backed by |
|---|---|---|
| `trendscope-data-engineering` | collectors, schemas, dbt, source integration | docs/data-contracts.md, datacheck, verify |
| `trend-detection-research` | scoring hypotheses → experiment variants | docs/scoring-methodology.md, experiment runner |
| `trend-backtesting` | running and reading backtests/experiments | docs/evaluation-guide.md, experiment report |
| `data-quality-auditor` | audits: spam, chain posts, generic terms, spikes, gaps, leakage | datacheck, evidence |
| `trend-investigator` | explaining terms, classifying, verdict suggestions | evidence, web search |

Seven more skills decide what to do and whether it worked: `design-principles`, `project-goals`, `empirical-research`,
`subtract-before-you-add`, `fix-root-causes`, `prove-it-works` and `show-me-your-work`. When to use each is in
`CLAUDE.md`; how they did on six real decisions is in
[framework-evaluation.md](agent-work/framework-evaluation.md). The last four are based on
[pstack](https://github.com/poteto/plugins/tree/main/pstack) (MIT, `.claude/skills/LICENSE.pstack`).

Skills hold procedures; facts live in docs (linked, not copied); deterministic checks live in scripts.
Not built: `trendscope-architecture` (CLAUDE.md + README cover it; a skill would duplicate them) and a
`source-researcher` skill (the evaluation rubric is in the source-researcher agent and the first step of the
data-engineering skill).

### Skill evaluation (Dec 18)

Each foundational skill was tested on a realistic task by two fresh Sonnet agents in isolated copies of the
repo: one with the skill, one with only CLAUDE.md and docs. Same prompt otherwise.

| Task | With skill | Without skill | Changes made to the harness |
|---|---|---|---|
| Add Lobsters as a post source | All touch points, 3 offline tests, verify (quick/data/pipeline/regress) and e2e passed; 64k tokens, 14 tool calls | Same touch points and tests; skipped e2e but proved terms reach `fct_term_signals` on synthetic data; 66k tokens, 14 calls | Both missed the new `_schema.parquet` until dbt failed and neither added an `author` rule → datacheck now errors on a missing schema file; skill adds the author rule and the synthetic end-to-end proof |
| Test a 2-of-3-days consistency gate | Variant in `experiments/variants/`, unit test, pytest + ruff, 2-of-3 and 3-of-3 in one spec, respected Google Trends' 7-day window; 61k tokens, 10 calls | Transform outside `variants/` (needed PYTHONPATH), no test, one variant, used 3 days for every source; 58k tokens, 8 calls | The two arms reached different numbers because they treated 7-day sources differently → skill now requires stating that choice in the spec |
| Should `min_g2` change? | Spec with primary/guardrails, one cached run (~10 s), joined added/dropped terms with labels (found deepseek and gpu lost at 15.13); 47k tokens, 6 calls | Same spec shape and conclusion; didn't check which dropped terms were labelled real; 44k tokens, 4 calls | Label join moved into the experiment report (missed real / added noise), plus first-half vs second-half hold rate; skill trimmed to the reading order |

Takeaways: CLAUDE.md and the docs already carried most of the value (both arms found the runner and the
rules). The research skill made the clearest difference: conventions, tests and consistent treatment of
sources. The backtesting skill's main contribution was a step that is now automated in the report. The
data-engineering skill's difference was in verification depth. Skills cost about +5-10% tokens.

## Agents and delegation

Default: the main session does the work. Delegate only when a task is independent, needs a lot of reading
whose detail the main session doesn't need, or benefits from an unbiased check.

| Agent | Model | Tools | Use |
|---|---|---|---|
| algorithm-researcher | opus | read, bash, write (experiments only by rule) | deep scoring research/experiments |
| qa-engineer | sonnet | read, bash (no edits) | independent verification of substantial changes |
| data-analyst | sonnet | read, bash (no edits) | data audits with many queries |
| trend-researcher | sonnet | read, bash, web | batches of term investigations |
| source-researcher | sonnet | read, web (no bash) | go/no-go on a new source before any code |

Rules: give an agent specific files, a question and a deliverable; agents return ≤ 400-word structured results,
not transcripts; never two agents editing the same files (use `isolation: worktree` for parallel implementation);
don't send two agents to investigate the same question; log agents used with `task.py log --agent`.

Workflows (who does what): **feature**: main session, contract → change → verify → qa-engineer if substantial.
**Scoring audit**: algorithm-researcher (formulas) and data-analyst (data) in parallel, main session merges; no
production edits. **Algorithm change**: research skill → experiment → owner approval → production edit → `verify
--tier regress`. **New source**: source-researcher → owner approval → data-engineering skill → verify e2e.
**Investigate trends**: trend-investigator skill (one term) or trend-researcher (batch). **Debugging**: reproduce →
smallest failing component (code/data/config/env) → fix root cause → regression test → `docs/failures.md` if the
class can recur.

## Control: what's enforced

`.claude/settings.json`:
- **deny**: reading/editing `.env`; editing `data/raw/**` and `data/mlflow.db`; `git push --force`, `git reset --hard`,
  `git clean`, `rm -r data*`.
- **ask** (needs the human): edits to production scoring files, `config/blocklist.txt`, requirements, workflows;
  `git commit/push/merge/rebase`, `pip install`, `rm`, `dagster job execute` (calls APIs, writes data).
- **allow** (no prompt): tests, lint, datacheck, backtest, experiment, harness scripts, read-only git.

Hooks (`.claude/hooks/`, Python stdlib only, < 1 s except lint):
- `SessionStart` → `session_start.py`: active tasks and next actions.
- `PostToolUse` on Edit/Write → `lint_edited.py`: ruff on the edited `.py` file; errors go back to Claude at once.
- `Stop` → `verify_gate.py`: if code/SQL/config changed after the last `verify.py` run, asks once to verify or
  explain; never loops (`stop_hook_active`).

Background agents can't answer permission prompts, so "ask" rules act as hard stops for them.

## Failure learning

Recurring failures go in [failures.md](failures.md) with the harness change that prevents them. Promote a
lesson into CLAUDE.md or a skill only when it recurred or caused real damage; otherwise fix it in a script or
test, which costs no context.

## Efficiency notes

- CLAUDE.md is ~50 lines; docs load only when a task needs them; skills load only on match (descriptions
  are ~200 characters each).
- Deterministic work is in scripts: datacheck, evidence dossiers, experiment reports and verify summaries
  replace repeated ad-hoc exploration.
- Experiment and regress results are cached and reusable when data and code fingerprints match.
- Receipts record agents used, retries and verification, so unnecessary delegation shows up when
  reviewing `.claude/tasks/completed/*/receipt.json`.
