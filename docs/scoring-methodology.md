# Scoring methodology

What production detection computes, read from the code. When this file and the code disagree, the code
wins: fix this file in the same change. Function names are given instead of line numbers so references
survive edits. Settings live in `config/sources.yaml` under `detection:`.

## Pipeline

| Step | Where | What it does to a series (one `source|category|term`) |
|---|---|---|
| Daily signal | `dbt/models/intermediate/int_term_daily.sql`, `fct_term_signals.sql` | Post sources: `value = 1000 × distinct authors mentioning the term ÷ distinct authors posting in that source+category that day`, `docs` = those authors. Watchlist sources (Wikipedia, Google Trends, GDELT) and games/charts carry raw levels with `docs = null`. YouTube views: `ln(1 + views/day)`. |
| Clean | `ml/quality.py: clean_signals` | Drops sources with < 10 real days (`source_status`), blocklisted terms, Bluesky/YouTube search words and their plural/joined forms, common English single words (Zipf ≥ 4) in text sources, and terms not 2× more common in their category than average (`category_specific`). `config/phrases.txt` terms skip the word filters. |
| Score | `ml/scoring.py: score_series` via `ml/score.py: compute_scores` | Windows: R = last `recent_days` (3; Google Trends 7 via `source_overrides`), B = the `baseline_days` (28) before R. Uncollected days are NaN, not 0 (`_covered`: a day counts if the source has ≥ 25% of its median rows; watchlist sources need the series' own row). Series with < 7 collected baseline days are dropped. |
| Source filters | `ml/score.py: compute_scores` | `min_level` (Google Trends 20, Wikipedia 100 views/day, GDELT 5 articles/day) and `min_nonzero_share` (Google Trends 0.7). Post sources need `min_recent_docs` (12) authors over R. |
| Gate + merge | `ml/scoring.py: leaderboard` | See below. |
| Post-process | `ml/score.py: build_leaderboard` | `merge_fragments` (drop a term when ≥ 80% of its posts mention a higher-ranked one), Google Trends check (`gt_confirmed`, label only), `label_trends`, topic clusters (`ml/clustering.py`). None of these reorder the board. |

## Per-series metrics (`score_series`)

With r̄, b̄ the means over collected days of R and B:

- **Spread floor:** `s_b = max(std_B (ddof=0), 0.5, 0.05·b̄, u·√max(b̄/u, 1))`, where `u` = the value of one post (`_count_floor`, Poisson noise for text shares).
- **velocity** `v = log2((r̄ + 1) / (b̄ + 1))` (`EPS = 1` in the series' own units).
- **zscore** `z = (r̄ − b̄) / s_b`: a 3-day mean against the spread of single days.
- **accel**: slope of a line fit to the R days (uncollected recent days filled with 0).
- **g2** (post sources only, `_log_likelihood` / `signed_g2`): Dunning log-likelihood of k₁ of n₁ authors in R vs k₀ of n₀ in B, signed by direction. 10.83 ≈ p < 0.001 for one test.
- **is_new**: first non-zero day ≥ start of R − 7 days (history visible to the call only).
- **cooling**: last collected day in R < b̄ + ½(max_R − b̄) and max_R > b̄. Label only.
- **anomaly**: IsolationForest (200 trees, contamination 5%, seed 42) on v, z, accel, log levels; only upward outliers; skipped under 20 series.
- **emergence_score** `E = 100 · [0.45·clip(z,0,10)/10 + 0.35·clip(v,0,5)/5 + 0.10·[accel>0] + 0.10·[anomaly]] · (0.5 + 0.5·S) · (1.15 if new)`, with `S = log1p(support) / max over the same call` (support = recent docs, else r̄). Weights: `scoring.WEIGHTS`.

## Leaderboard (`leaderboard`)

1. Eligible: `E ≥ min_score (10)` and (`z ≥ 1.5 and v ≥ 0.32` or `z ≥ 0.75 and v ≥ 0.58`) and, for post sources, `g2 ≥ min_g2 (10.83)`.
2. Merge spellings with `term_key` (no `#`, no spaces, singular). Best series gives term/category/cooling; v, z, docs, new, anomaly are maxima.
3. **Corroboration:** `n_sources_agree` = distinct sources in the group with z > 2; `trend_score = max E × (1 + 0.25·max(n − 1, 0))`.
4. `_drop_subsumed` (a word ≥ 60% covered by a phrase; near-duplicate phrases within 5%), ≤ `max_per_category` (12) per category, top `top_k` (50) plus each source's top 5.

## Labels (`label_trends`)

- **format** `chain_post` when ≥ 50% of the term's recent social authors came from chain posts (same first line from 5+ Bluesky accounts), else `post`.
- **evidence**: `demand` when any source is in `DEMAND_SOURCES` (search, reading, playing, listening, non-buzz charts) or `gt_confirmed`; `buzz only` when only social/buzz sources; `demand + buzz` when both. `BUZZ_CHART_SOURCES` in `trendscope/config.py`.

## Known weaknesses (research backlog)

From the scoring audit (Dec 18, replay of main c496d93 on Nov 24 – Dec 16). Status says whether it was
measured or still needs a backtest. Numbers are on ~200 flags and only a handful of labels: treat as leads.

| # | Issue | Status | Pointer |
|---|---|---|---|
| 1 | Board turns over fast (consecutive boards share ~41-54% of terms; ~31-43% of terms last one day) | measured | `recent_days: 3` |
| 2 | One-day spikes pass: z uses a 3-day mean vs single-day spread; ~14% of flags have > ⅔ of the window on one day | measured | `spike_share` in experiments |
| 3 | z and G2 rank post series almost identically (Spearman 0.91-0.99); G2 adds value only at low counts | measured | gate in `leaderboard` |
| 4 | `EPS = 1` makes low-volume growth depend on sample size (0→1 YouTube post ≈ v 4.7) | measured | `velocity` |
| 5 | Acceleration fills gaps with 0; warm-up and coverage define "a real day" differently | verified in code | `score_series`, `source_status` |
| 6 | ~66-86 series tested daily with fixed z gates and no FDR control (watchlist sources only have z) | arithmetic case | `leaderboard` |
| 7 | `S` is normalized per call, so E depends on which other series share the batch | verified in code | `_emergence` |
| 8 | Agreement counts dependent sources (youtube + youtube_views) and almost never fires | measured | `n_sources_agree` |
| 9 | Novelty bonus fires for most terms of a source that just finished warming up | measured | `is_new` |
| 10 | Cooling flips ~37% day to day | measured | `cooling` |
| 11 | One rule set for all categories; hold rate ranges from ~5% (memes) to ~74% (gadgets) | measured | `detection.leaderboard` |
| 12 | Google Trends check skips the level/flicker filters; replay sees rescaled values (leak) | verified in code | `_confirm_with_google_trends`, `stg_gtrends.sql` |
| 13 | IsolationForest forces ~5% outliers per batch | verified in code | `_isolation_flags` |

Design and run experiments for these with the `trend-detection-research` skill; never by editing
production code first (decision [0003](decisions/0003-scoring-baseline-and-gates.md)).
