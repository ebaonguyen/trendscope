# Trendscope

Detects emerging consumer and internet trends (products, memes, food, games, media) from ~25 free sources
before they peak. Daily GitHub Action → Dagster job: ingest → Parquet in `data/raw/` (committed) → dbt on
DuckDB → statistical scoring → `data/marts/*.parquet` (committed) → Streamlit dashboard. No database server.
The README's "How it works" table is the architecture overview; read it once per session if you need the map.

## Layout
`trendscope/ingest/` one module per source · `trendscope/storage.py` raw schemas · `dbt/models/` staging →
intermediate → `fct_term_signals` · `trendscope/ml/scoring.py` per-series metrics + leaderboard ·
`trendscope/ml/score.py` orchestration, marts, MLflow · `trendscope/ml/backtest.py` replay ·
`trendscope/ml/experiment.py` variants vs production · `trendscope/ml/scope.py` Roblox-native vs cross-platform
(after the leaderboard, never changes it; [docs/trend-scope.md](docs/trend-scope.md)) · `app/` dashboard · `config/sources.yaml` what to watch +
detection settings · `data/review/leaderboard_review.csv` hand labels (owner edits it; don't rewrite it).

## Commands
- Setup: `pip install -r requirements.txt && (cd dbt && dbt parse)`; warehouse: `cd dbt && dbt build --quiet` (~15 s)
- Verify a change: `python scripts/harness/verify.py` (picks tiers from the diff; `--tier quick|data|pipeline|e2e|regress|all`)
- Tests / lint: `pytest -q` (~8 s, no network) · `ruff check .`
- Data checks: `python -m trendscope.datacheck` (read-only) · `python -m trendscope.health`
- Backtest: `python -m trendscope.ml.backtest --start 2026-11-24 --end 2026-12-16` (~3 min)
- Experiment: `python -m trendscope.ml.experiment experiments/specs/<id>.yaml` (cached; seconds on re-runs)
- Offline demo: `make demo`. Then re-run `cd dbt && dbt parse --quiet`: dbt bakes the data path into its manifest.

## Rules
- Production scoring (`ml/scoring.py`, `ml/score.py`, `ml/quality.py`, `config/sources.yaml: detection`,
  `config/blocklist.txt`) changes only with the owner's approval, after an experiment ([0003](docs/decisions/0003-scoring-baseline-and-gates.md)).
- `data/raw/` is append-only and written only by collectors. Never edit, rewrite or delete data files.
- Collectors never fail the run: errors log and land 0 rows ([0002](docs/decisions/0002-best-effort-collectors.md)).
- Tests never call live APIs. No AI calls or paid services in the pipeline without approval
  (one exception: the optional Gemini check, [0006](docs/decisions/0006-optional-ai-check.md)).
- Don't commit, push or merge unless asked. Never print or store secrets (`.env`, workflow secrets).
- Report results as: changed / tested (command → result) / failed / not tested and why / risks / approval needed.
  Only claim what a command actually showed.

## Making decisions
Seven skills decide what is worth doing and whether it worked. Invoke each when its question comes up:

| Question | Skill |
|---|---|
| Is this idea, source or algorithm worth it? | `empirical-research` |
| Do we already have it, or can something go instead? | `subtract-before-you-add` |
| Which goal does it move, from what baseline? | `project-goals` |
| Which option fits, when good things conflict? | `design-principles` |
| Why is this wrong? | `fix-root-causes` |
| Did it really work? | `prove-it-works` |
| Can someone check this later? | `show-me-your-work` |

They combine in this order: open the log → research or diagnose → choose → build → prove → close the log.
- **New or changed scoring:** empirical-research, project-goals, design-principles, prove-it-works, show-me-your-work.
- **Recurring false positive or failure:** fix-root-causes, prove-it-works, show-me-your-work.
- **New source:** empirical-research, subtract-before-you-add, project-goals, design-principles, and a log if it's a real candidate.
- **Small fix:** prove-it-works alone.

The other skills say how to do the work here (collectors, experiments, backtests, audits, term lookups).

**Needs Eric's approval:** production scoring and filters; adding or removing a source, dashboard page, dependency or
paid/AI service; workflow changes; trading a labelled-real trend for less noise; changes to the principles or to
targets. Research, experiments, docs, tests and bug fixes that leave the board unchanged don't.

**Conflicts:** use the order in [design-principles.md](docs/principles/design-principles.md#when-principles-conflict).
If it doesn't settle the choice, bring Eric the options with one recommendation. Rules in this file win over any skill.

**Upkeep:** when a change makes a number in the principles or [project-goals.md](docs/goals/project-goals.md) stale, fix
it in the same change. Propose a new principle only from a decision the current ones couldn't settle.

## Where knowledge lives (load only what the task needs)
- Data rules and source touch points: `docs/data-contracts.md`
- Scoring formulas and known weaknesses: `docs/scoring-methodology.md`
- Backtest metrics, leakage, comparison rules: `docs/evaluation-guide.md`
- Decisions: `docs/decisions/` · Harness (tasks, verification, agents, hooks): `docs/harness.md`
- Skills (`.claude/skills/`) hold the procedures: `trendscope-data-engineering`, `trend-detection-research`,
  `trend-backtesting`, `data-quality-auditor`, `trend-investigator`. Use them instead of re-deriving the steps.
- Term evidence (series, spikes, resurgence, authors, posts, label): `python -m trendscope.evidence "<term>"`

## Working on substantial tasks
Multi-step or multi-session work gets a task: `python scripts/harness/task.py new <id> --kind ... --goal ...`,
then fill `task.yaml` (the contract), log decisions/failures with `task.py log`, keep the handoff in `notes.md`,
and `task.py close` (it checks verification and writes a receipt). Same failure twice: stop and escalate.
Small tasks skip this. Work directly in the main session; delegate to `.claude/agents/` only for independent,
well-scoped work (see `docs/harness.md`).
