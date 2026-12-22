# Evaluation guide

How to judge a detection change. Tools: `python -m trendscope.ml.backtest` (production replay, prints a
summary) and `python -m trendscope.ml.experiment SPEC` (production + variants side by side, cached, with a
report). Both need the warehouse: `cd dbt && dbt build`.

## What the replay does

For each day D in the range: score only signals dated ≤ D (`score.compute_scores`, the production code),
build the leaderboard (no live Google Trends check, no clustering), then look `horizon` (7) days ahead.

`held` (per flag) = the term's top series really rose ≥ 25% over the baseline before its window **and** the
mean over the next 7 days keeps ≥ half that rise. Measured on collected days only, independent of model
internals, so different scorings stay comparable. Empty when the next 7 days aren't in the data yet or the
baseline has < 7 collected days. **It is a persistence proxy, not ground truth**: a real meme that peaks
fast fails it; a slow evergreen term passes it.

## Metrics (experiment report)

| Metric | Meaning | Read it as |
|---|---|---|
| flags / unique_terms / avg_board | board size | context, never a goal: more flags is not better |
| held_judged | flags with a `held` value | the sample size behind hold_rate |
| hold_rate | share of judged flags that held | primary persistence metric; ≈ 1 − false-positive rate under the proxy |
| board_overlap | mean Jaccard of consecutive boards | stability; higher = steadier board |
| one_day_terms | share of terms on the board for one day only | blips |
| spike_flags | flags with > ⅔ of the recent window on one day | spike sensitivity |
| precision / labelled | real ÷ marked, over unique flagged terms with a verdict in `data/review/leaderboard_review.csv` | ground truth, but tiny samples |
| real_found / noise_flagged | labelled real / noise terms the variant flagged | found trends and false positives (labelled only) |
| rank_auc (low, high) | chance a labelled real term's best score beats a labelled noise term's, 95% bootstrap interval over terms | ranking quality; 0.5 = coin flip. The interval is wide on tens of terms |
| top3_precision / top1_noise | real ÷ (real + noise) among each day's top 3; days whose #1 is labelled noise | what a reader sees first |
| lead_days_real | median days from first flag to the series' peak, over real terms | earliness (internal) |
| recall_labelled / labelled_real | share of terms marked `real` that the variant flagged in the range | missed trends (only among labelled terms) |
| by_category / by_source | hold_rate with n | where a change helps or hurts |
| added / dropped | terms only one side flagged, with held | read these by hand: they are the actual change |

**Lead time** is measured from our own data only: `days_to_peak` per flag = days from the flag to the
series' peak (within the baseline window before and the data after), and `lead_days_real` = the median over
terms labelled real, counted from their first flag. Positive = flagged before the peak. It is not lead time
versus the outside world (no external "went mainstream" date). `recall_labelled` only covers
labelled terms, all of which some version flagged. For **true recall** among candidates the model scored, fill in the
blind sheet `data/review/missed_trends.csv` (drawn by `python -m trendscope.label_sheet`) and run it with
`--estimate`. Terms below the 12-account bar or from sources still warming up are outside it. Say so in reports.

## Rules

1. **Decide the primary metric and guardrails before running** and write them in the spec
   (`primary_metric`, `guardrails`). Don't switch metrics after seeing results.
2. **Same days, same data, same code** for baseline and variant. The experiment runner guarantees it within
   a run (baseline = production config, always first). Across runs compare only when `data` and `code`
   in the report header match.
3. **Never optimize for flag count**, and don't accept a gain in hold_rate that comes only from a shorter
   board without reading the dropped terms.
4. **Small samples:** differences under ~5 points of hold rate on n < 100 judged flags are noise. Per-category
   numbers with n < 15 are anecdotes. Report n next to every rate.
5. **Precision on labels** needs ≥ 30 labelled terms in the range before it can decide anything; until then
   it's a guardrail (no large drop), not a target.

## Leakage checklist

The replay must use only what was knowable on day D. Known leaks (from the scoring audit):

- **Google Trends rescaling:** `stg_gtrends` keeps the newest fetch per term, and Google rescales each fetch
  to its own window maximum. Fixed in the replay (#21): `backtest._known_on` gives each day the newest fetch
  that existed then (the experiment runner uses it too). Days before the first stored fetch have no Google
  Trends data. Live daily scoring still uses the newest fetch, which is correct for "today".
- **Chain-post share** and **first_seen / is_new** use whatever history is passed in; check that a variant
  doesn't read beyond `sig[sig.date <= as_of]` (the `scores_transform` gets exactly that frame).
- **Labels:** verdicts were given after the fact. Tuning thresholds on the same labelled terms you report
  precision on is overfitting; hold some out or report it as in-sample.
- **Config drift:** blocklist entries added after seeing a term's noise remove it from every past day too.
  Note blocklist changes in the experiment report.

## Comparing against production code (not config)

For a change to scoring code, `python scripts/harness/verify.py --tier regress` runs the production
backtest from `origin/main` (in a temporary worktree) and the working tree on the same 14 days and
warehouse, then prints metric deltas and added/dropped terms. Result `changed` is evidence for a human,
not a pass/fail.

## Frozen baselines (`experiments/baselines/`)

The daily data keeps growing and some sources backfill, so "replay Dec 19" can drift. A frozen baseline pins
one run: its scoring inputs (`inputs/`: signals as the run saw them, Wikipedia top-1000 rows, the week's HN
posts) and the marts it wrote (`original/`, from its commit), with sha256 hashes in `manifest.json`.

- `2026-12-20` is the reference for the Dec 2026 detection-quality work (scores as of Dec 19). Replaying it
  with the old settings reproduces the original board and scores (`tests/test_baseline.py`).
- `python -m trendscope.ml.baseline` compares production scoring now with that run: board size, brand-new,
  rejected generic terms, confirmations, score and Wikipedia z distributions, terms that entered or left.
  `verify.py --tier regress` runs it plus the slow baseline tests.
- One day is a case study, not a measure of precision: use it to show a known failure is fixed and nothing
  else moved, and the range replay + labels for precision. Never edit a baseline; freeze a new one
  (`--freeze --as-of D --ref COMMIT --name RUNDATE`).

## MLflow

Daily pipeline runs log to `data/mlflow.db` (committed, experiment per pipeline). Experiments log only with
`--mlflow`, to `.cache/experiments/mlflow.db` (not committed) under `trendscope-experiments`, one run per
variant, tagged with spec, git rev and data fingerprint. The committed `experiments/runs/<id>/` files are
the record of truth; MLflow is for browsing.
