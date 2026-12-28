# Decision records

One file per decision that is expensive to reverse or that future changes must respect. Copy
`.claude/templates/decision.md`, number it next, and link it from the code or doc it governs. Don't record
trivial implementation choices. Superseded records stay, marked `superseded by NNNN`.

| # | Decision | Status |
|---|---|---|
| [0001](0001-git-parquet-storage.md) | Raw and mart data are Parquet files committed to git; no database server | accepted (recorded from existing design) |
| [0002](0002-best-effort-collectors.md) | A failing source lands 0 rows and never fails the run | accepted (recorded from existing design) |
| [0003](0003-scoring-baseline-and-gates.md) | Production scoring is the baseline; changes go through experiments and approval | accepted |
| [0004](0004-backtest-held-proxy.md) | Backtest judges flags by persistence (`held`) plus hand labels | accepted, revisit |
| [0005](0005-claude-code-harness.md) | Claude Code harness: few skills, few agents, scripts and hooks for checks | accepted, revisit |
| [0006](0006-optional-ai-check.md) | One optional AI call a day (Gemini free tier) may reject terms that name nothing | proposed |
