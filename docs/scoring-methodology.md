# Scoring methodology

What production detection computes, read from the code. When this file and the code disagree, the code
wins: fix this file in the same change. Function names are given instead of line numbers so references
survive edits. Settings live in `config/sources.yaml` under `detection:`.

## Pipeline

| Step | Where | What it does to a series (one `source|category|term`) |
|---|---|---|
| Daily signal | `dbt/models/intermediate/int_term_daily.sql`, `fct_term_signals.sql` | Post sources: `value = 1000 × distinct authors mentioning the term ÷ distinct authors posting in that source+category that day`, `docs` = those authors. Watchlist sources (Wikipedia, Google Trends, GDELT) and games/charts carry raw levels with `docs = null`. YouTube views: `ln(1 + views/day)`. |
| Clean | `ml/quality.py: clean_signals` | Drops sources with < 10 real days (`source_status`), blocklisted terms, YouTube search words and their plural/joined forms, common English single words (Zipf ≥ 4) in text sources, and terms not 2× more common in their category than average (`category_specific`). `config/phrases.txt` terms skip the word filters. |
| Score | `ml/scoring.py: score_series` via `ml/score.py: compute_scores` | Windows: R = last `recent_days` (3; Google Trends 7 via `source_overrides`), B = the `baseline_days` (28) before R. Uncollected days are NaN, not 0 (`_covered`: a day counts if the source has ≥ 25% of its median rows; watchlist sources need the series' own row). Series with < 7 collected baseline days are dropped. |
| Source filters | `ml/score.py: compute_scores` | `min_level` (Google Trends 20, Wikipedia 100 views/day, GDELT 5 articles/day) and `min_nonzero_share` (Google Trends 0.7). Post sources need `min_recent_docs` (12) authors over R. |
| Generic words | `ml/quality.py: flag_generic_terms` (`detection.generic_terms`) | Hacker News words with Zipf ≥ 3.0, and phrases made only of them, get a `rejected_reason` unless written as a name (every word capitalized mid-title in ≥ 60% of sentence-case mentions, ≥ 3 mentions). `min_story_share` can also let a word through when that share of its distinct titles has one of its top 3 co-terms; it's off (null) since Dec 2026, when a story about "discrete logarithms" kept putting "discrete" on the board. Cost: "encryption", marked real. phrases.txt and watchlist seeds are exempt. Rows stay in `trend_scores`; also written to `rejected_terms` / `rejected_history`. Experiment `tags_and_words_2026_12`. |
| Top lists | `ml/scoring.py: list_args` | Sources that only report a daily top N (`LIST_SOURCES`: Steam, Twitch, Roblox, all charts) are scored on observed days only: absent = unknown, not 0. A series needs `list_sources.min_baseline_days` (14) observed baseline days, so weekly peaks (#caturday, weekend players) are compared with earlier weeks. A newcomer to a list isn't scored; it still shows on the pages that read the lists directly. |
| Tag-only terms | `ml/quality.py: flag_tag_only_terms` (`detection.tag_only_terms`) | YouTube terms get a `rejected_reason` when `title_share` < 0.1. `title_share` = recent videos with the term in the title ÷ recent videos with it anywhere (title, tags, description). Channels paste the same tag block under unrelated videos with different titles, which the copied-posts check can't see. phrases.txt and watchlist seeds are exempt. Experiment `tags_and_words_2026_12`. |
| AI check | `ml/ai_check.py` (`detection.ai_check`) | Gemini sorts board terms into thing / kind / filler from the term and up to 4 titles. Kinds in `reject` get a `rejected_reason`, and the board is rebuilt without them. Asked twice, and only matching answers count. `reject: [filler]`. Inert without `GEMINI_API_KEY`. Not in the backtest or experiment replays; measured on labels by `python -m trendscope.ml.ai_check`. Decision [0006](decisions/0006-optional-ai-check.md). |
| Still popular | `ml/formats.py: still_popular` (`detection.still_popular`) | Not a growth test. Adds established meme formats to the board (`still_popular` = true, `trend_score` = 40 × channels ÷ (channels + 30): 10, the rising bar, at the 10-channel minimum). No age limit. Joins spellings ("in this town" = #inthistown) and the meme categories over 14 days; needs 10 channels, 6 days, 3 channels in the last 3 days, half of them saying it in a title, 4 using it as one hashtag, a median view rank ≥ 0.45 and ≥ 65% of its channels in meme categories. Weakness: thresholds were set on Dec 18 to 27 around one known format; the backtest and experiment replays don't include these rows. Experiment `still_popular_2026_12`. |
| Copied posts | `ml/quality.py: flag_copied_posts` | YouTube terms get a `rejected_reason` when `text_share` < `copied_posts.min_text_share` (0.5). `text_share` = distinct texts ÷ distinct accounts over R (`features.copy_key`: first 12 words of the first line; `texts` in `int_term_daily`, summed per day). Accounts pasting one text aren't independent observations, which z, G2 and the support bar all assume. phrases.txt terms are exempt. Experiment `copied_posts_2026_12`. |
| Gate + merge | `ml/scoring.py: leaderboard` | See below. |
| Post-process | `ml/score.py: build_leaderboard` | `merge_fragments` (drop a term when ≥ 80% of its posts mention a higher-(drop a term when ≥ 80% of its posts mention a higher-ranked one, or, with `detection.same_story`, when it shares ≥ 60% of the smaller term's posts and ≥ 40% of its own with any term already in the story) (`gt_confirmed`, label only), `label_trends`, topic clusters (`ml/clustering.py`). None of these reorder the board. |

## Per-series metrics (`score_series`)

With r̄, b̄ the means over collected days of R and B:

- **Spread floor:** `s_b = max(std_B (ddof=0), 0.5, 0.05·b̄, u·√max(b̄/u, 1))`, where `u` = the value of one post (`_count_floor`, Poisson noise for text shares).
- **velocity** `v = log2((r̄ + 1) / (b̄ + 1))` (`EPS = 1` in the series' own units).
- **zscore** `z = (r̄ − b̄) / s_b`: a 3-day mean against the spread of single days (`zscore_method = std`).
- **robust log z** for level sources in `detection.level_scoring.sources` (Wikipedia; also the top-1000
  breakouts), `zscore_method = robust_log`, see below.
- **abs_growth** `r̄ − b̄` in the series' own units (extra views/day for Wikipedia); `min_abs_growth` in
  `source_overrides` gates on it. **spike_share** = largest recent day ÷ window total; **baseline_days_n** = collected
  baseline days. Both feed the board's `confidence` label.
- **accel**: slope of a line fit to the R days (uncollected recent days filled with 0).
- **g2** (post sources only, `_log_likelihood` / `signed_g2`): Dunning log-likelihood of k₁ of n₁ authors in R vs k₀ of n₀ in B, signed by direction. 10.83 ≈ p < 0.001 for one test.
- **is_new**: first non-zero day ≥ start of R − 7 days (history visible to the call only).
- **cooling**: last collected day in R < b̄ + ½(max_R − b̄) and max_R > b̄. Label only.
- **emergence_score** `E = 100 · [0.45·clip(z,0,10)/10 + 0.35·clip(v,0,5)/5 + 0.10·[accel>0]] · (0.5 + 0.5·S) · (1.15 if new)`
  (an IsolationForest term was removed in #21; it changed no board in the Nov 24 - Dec 16 backtest), with `S = log1p(support) / max over the same call` (support = recent docs, else r̄). Weights: `scoring.WEIGHTS`.
  Each part is kept as a column (`score_z`, `score_velocity`, `score_accel`, `support_mult`, `novelty_mult`;
  `_emergence_parts`) and carried to the board for the dashboard's "Why this score".

## Wikipedia: robust z on log pageviews (`_log_zscore`)

**Why the old z exploded.** The 178,000 z-scores came from the top-1000 breakouts (`wiki_breakouts`):
`fct_wiki_top_daily` only has a row on days an article made the top 1000, `_dense` filled the other days with 0,
so `b̄ = 0`, `std = 0`, `s_b = 0.5` (the floor) and "Going postal" at 89,081 views/day got z = 89,081 / 0.5.
Two errors stack: a missing day is *censored* (below that day's cutoff, ~7,500 views), not 0; and a fixed 0.5
floor is meaningless for counts in the thousands. On the watchlist the same formula gives a page going
1 → 20 views/day z = 19/0.5 = 38, far past every gate, although 20 views/day is a handful of readers; any
noisy big page with the same tenfold rise can score lower.

**Formula.** On `y = ln(1 + views)` over collected days:

    z_log = (mean_R(y) − median_B(y)) / max(1.4826 · MAD_B(y), min_log_spread, 1 / sqrt(expm1(median_B(y)) + 1))

- log: pageviews are multiplicative (a page doubling is the same event at 100 or 10,000 views), so a difference of
  logs is a growth ratio and the spread is a relative noise level.
- median / MAD: one viral baseline day doesn't inflate the spread and hide a later rise.
- `min_log_spread` (0.10): the 25th percentile of watchlist articles' log MAD in Dec 2026; a flat baseline can't
  claim less noise than a healthy page has.
- Poisson floor `1/sqrt(λ)`: sd(ln X) of a count with mean λ; 0.71 at 1 view/day, 0.01 at 10,000. Small pages are
  uncertain because they're small, not because their history is flat.
- Top-1000 breakouts: missing days are filled with that day's cutoff (`fill_censored`), an upper bound, so growth
  is a lower bound and z can't explode. Novelty uses the first day in the list.

| case | old z | new z |
|---|---:|---:|
| 1 → 20 views/day, flat | 38 | 3.3 |
| 0 → 20 views/day | 40 | 3.0 |
| 1,000 → 10,000, flat | 180 | 23 |
| Going postal (top 1000, Dec 19) | 178,163 | 14.4 |

Absolute growth is a separate signal (`abs_growth`, `min_abs_growth` gate), so "relative growth on a big base" and
"many extra readers" are both visible. Tradeoff: on noisy mid-sized pages the robust z is a bit lower than the std z
would be when the baseline was quiet, and pages under ~20 views/day essentially can't reach high z.
No cap is applied: the bound comes from the floors (|z| ≤ ln(ratio) / 0.10).

## Leaderboard (`leaderboard`)

1. Eligible: `E ≥ min_score (10)` and (`z ≥ 1.5 and v ≥ 0.32` or `z ≥ 0.75 and v ≥ 0.58`) and, for post sources, `g2 ≥ min_g2 (10.83)`.
0. Series with a `rejected_reason` are dropped.
2. Merge spellings with `match_key`: `normalize_term` (lowercase, NFKC, no Wikipedia "(disambiguation)", no
   `[tags]`, emoji, ™ or punctuation, "&" → "and", no leading "the"), then `term_key` (no `#`, no spaces, singular),
   then `config/aliases.txt` (curated renamings, e.g. "gta 6 = gta vi"). Best series gives term/category/cooling
   and the explain columns; v, z, docs, new are maxima.
3. **Corroboration:** `n_sources_agree` = independent source *families* (`SOURCE_FAMILIES`: youtube + youtube_views,
   steam players + charts, wikipedia + top, Google Trends +
   trending count once) with a qualifying series at z > `confirm_min_zscore` (2); `confirm_by: sources` is the old
   distinct-source count. `trend_score = max E × confirm_mult`, `confirm_mult = 1 + 0.25·max(n − 1, 0)`.
   `confirmed_by` lists each agreeing series as `source: 'term' (direct | normalized | alias, z)`.
   No embedding/semantic model is used: matches are exact after normalization, or curated.
5. **Confidence** (`add_confidence`, label only): low for a one-day spike (> ⅔ of the window), < 14 baseline days or
   < 20 accounts; high for 2+ families or a steady rise on 21+ baseline days; else medium.
4. `_drop_subsumed` (a word ≥ 60% covered by a phrase; near-duplicate phrases within 5%), ≤ `max_per_category` (12) per category, top `top_k` (50) plus each source's top 5.

## Labels (`label_trends`)

- **format** `chain_post` when ≥ 50% of the term's recent social authors came from chain posts (same first line from 5+ accounts), else `post`.
- **evidence**: `demand` when any source is in `DEMAND_SOURCES` (search, reading, playing, listening, non-buzz charts) or `gt_confirmed`; `buzz only` when only social/buzz sources; `demand + buzz` when both. `BUZZ_CHART_SOURCES` in `trendscope/config.py`.

## Trend scope (after the board)

`ml/scope.py` labels topics Roblox-native, adopted by Roblox, cross-platform, emerging or uncertain, and scores
Roblox momentum, cultural momentum and Roblox adoption. It reads the board and `trend_scores` and changes neither;
formulas and rules are in [trend-scope.md](trend-scope.md).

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
| 8 | ~~Agreement counts dependent sources (youtube + youtube_views)~~ families since Dec 2026; still almost never fires because few sources are scored | measured | `n_sources_agree` |
| 14 | ~~Wikipedia z on near-zero / censored baselines (z up to 178,000)~~ | fixed Dec 2026 (`level_scoring`) | `_log_zscore`, `fill_censored` |
| 15 | Generic dictionary words from HN (single-category, so `category_specific` never applies) | Dec 2026: `generic_terms`; labels too few to measure precision | `flag_generic_terms` |
| 9 | Novelty bonus fires for most terms of a source that just finished warming up | measured | `is_new` |
| 10 | Cooling flips ~37% day to day | measured | `cooling` |
| 11 | One rule set for all categories; hold rate ranges from ~5% (memes) to ~74% (gadgets) | measured | `detection.leaderboard` |
| 12 | ~~Google Trends check skips the level/flicker filters; replay sees rescaled values~~ | fixed in #21 (`_source_filters`, `backtest._known_on`) | — |
| 13 | ~~IsolationForest forces ~5% outliers per batch~~ | removed in #21 | — |

Design and run experiments for these with the `trend-detection-research` skill; never by editing
production code first (decision [0003](decisions/0003-scoring-baseline-and-gates.md)).
