# Project goals

What success means, how it is measured, and where it stands. Baselines were measured on Dec 28 2026 at commit
`fefb13f`. Definitions of the backtest metrics are in [evaluation-guide.md](../evaluation-guide.md).

**Overall goal:** a short daily board where a reader finds specific things that are rising, before they peak, and
can see why each one is there.

**Status:** *established* = the code already computes it. *Proposed* = needs Eric's agreement, and usually a small
script or labels. Targets are recommendations, and "none yet" means the evidence can't support a number.

## Scorecard

| Goal | Metric | Status | Baseline | Recommended target |
|---|---|---|---|---|
| **Discovery quality** | `hold_rate`: flags that keep half their rise a week later | established | 0.32 (n=117 flags, 39 terms; 95% interval by term 0.21-0.42) | none yet. Guardrail: no drop larger than the noise below |
| | `one_day_terms`; `board_overlap` | established | 0.23; 0.43 | none: context only |
| **Precision** | real / marked terms, too_late counted as not real | established | 0.78 (28 of 36), in-sample | first a blind figure on terms labelled after a rule is fixed; then hold it |
| | `top3_precision` | established | 1.00 on Nov 24 - Dec 20, with one noise term on the boards | keep noise out of each day's top 3 |
| **Recall** | `label_sheet --estimate`: share of real candidates the board showed | established | 0.82 (0.73-0.90) from 58 blind marks | redraw the sheet: 18 of its 60 terms came from Bluesky, since removed |
| **Early detection** | days from first flag to the series' peak, real terms | established (`lead_days_real`) | median 0; 5 of 28 flagged before the peak, 11 on the day, 12 after | median of at least 1 day. It is the smallest value that means "before the peak" |
| | days ahead of an outside "went mainstream" date | proposed | not measurable: no outside dates are collected | none yet |
| **Corroboration** | flags with 2+ independent source families | established (`n_sources_agree`) | 7 of 176 flags, all one term (sonny angel) | none yet: find out whether terms overlap across sources at all before setting one |
| | precision of confirmed vs unconfirmed flags | proposed | not measurable with one term | none yet |
| **Classification** | scope label accuracy (Roblox-native, adopted, cross-platform) | proposed | no labels exist | label about 50 topics first |
| | Gemini filler check: noise removed / wanted terms lost | established | 39% of 57 / 1 of 70, in-sample | the bar set before it ran: at least 40% / at most 5% |
| **Collection reliability** | days with data landed, of days scheduled | proposed | 11 of 12 (Dec 16-27); Dec 23 lost | every day: a lost snapshot day can't be refilled |
| | daily run time against its 45-minute limit | proposed | 38-45 min on the five completed runs Dec 22-27 | under 30 min. Without GDELT's 35-39 min the rest takes about 10 |
| | watchlist terms landed, of terms asked for | proposed | GDELT 10-15 of 27 every run | none until GDELT's place is decided |
| | `trendscope.health` alerts | established | 0 on Dec 27, while GDELT landed under half its terms | see the gap below |
| **Data quality** | dbt tests; `datacheck` errors | established | dbt build 40 of 40 pass; `datacheck` crashes on current data (fix waiting in PR 27) | all pass, 0 errors |
| **Dashboard usefulness** | board rows with a sample post and a confidence label | proposed | 14 of 14 (Dec 26 board) | all rows |
| | rows marked low confidence | proposed | 10 of 14 (Dec 26 board, made before the Dec 28 filters) | none yet |
| | whether Eric acted on or followed up a row | proposed | not recorded | none yet |

Ranges: hold rate, stability and top 3 use Nov 24 - Dec 20, so every flag has seven later days. Precision, lead time
and corroboration use Nov 24 - Dec 27. Reproduce with
`python -m trendscope.ml.backtest --start 2026-11-24 --end 2026-12-20` and
`experiments/runs/framework_eval_2026_12/evaluate.py`.

## What the baselines can't tell you

- **They are in-sample.** The filters were written after reading these labels, so 0.78 is a ceiling for new terms.
- **Order can't be judged any more.** Only two labelled-noise terms (ssh, meta) still reach the boards, so
  `rank_auc` has almost nothing to compare. Ranking work needs new labels, not new formulas.
- **Scored history is mostly Hacker News** (87 of 176 flags). YouTube has been scored since Dec 22. Memes have 1
  real label out of 25.
- **`hold_rate` punishes fast memes and rewards slow evergreens** ([0004](../decisions/0004-backtest-held-proxy.md)).
- **`health` compares a source with its own past**, so a source that has always landed half its rows reads as ok.

## What a difference must beat

Use the larger of these as the noise bar when comparing two versions:

- Hold rate: 5 points under 100 judged flags. On 39 terms the interval above spans 21 points, so read the changed
  terms by name before trusting a rate.
- Label precision: decides nothing under 30 labelled terms. One label moves today's figure by about 3 points.
- Ranking: a paired 95% interval above 0, on terms labelled after the variant was fixed.

## Order of work these numbers suggest

1. Stop losing days (collection reliability): everything else depends on the history.
2. Label new board terms weekly: precision, ranking and classification all wait on labels.
3. Earliness, which is the purpose and the weakest result.

## Keeping this current

Re-measure after a change to scoring, sources or labels, and replace the baseline with its date and commit. A
proposed metric becomes established when code computes it. Targets change only with Eric's agreement, and never in
the same change that is being judged against them.
