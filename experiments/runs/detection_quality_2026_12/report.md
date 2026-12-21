# Experiment detection_quality_2026_12

**Hypothesis:** (1) Rejecting single dictionary words from Hacker News that are used neither as a name nor about one story removes generic words without losing labelled-real terms. (2) A robust z on log pageviews (median/MAD, floored at 10% and Poisson noise) keeps Wikipedia z-scores in a sane range without changing which watchlist articles qualify much. (3) Counting independent source families instead of sources for confirmation does not change the board today (few sources are scored), but stops dependent sources (youtube + youtube_views) from confirming each other once they are.

Range 2026-11-24 to 2026-12-19, horizon 7 days, code 9cfcc09+dirty, data 2739cfb63a38fccd.

| metric | baseline | generic_hn | wiki_log | families | all_on |
|---|---:|---:|---:|---:|---:|
| flags | 182 | 168 | 186 | 182 | 172 |
| unique_terms | 68 | 63 | 68 | 68 | 63 |
| avg_board | 7.0 | 6.5 | 7.2 | 7.0 | 6.6 |
| held_judged | 146 | 134 | 150 | 146 | 138 |
| hold_rate | 0.185 | 0.194 | 0.187 | 0.185 | 0.196 |
| hold_first_half | 0.212 | 0.225 | 0.216 | 0.212 | 0.229 |
| hold_second_half | 0.091 | 0.094 | 0.088 | 0.091 | 0.091 |
| board_overlap | 0.39 | 0.39 | 0.4 | 0.39 | 0.4 |
| one_day_terms | 0.279 | 0.27 | 0.279 | 0.279 | 0.27 |
| spike_flags | 0.176 | 0.179 | 0.172 | 0.176 | 0.174 |
| labelled | 43 | 42 | 43 | 43 | 42 |
| precision | 0.674 | 0.667 | 0.674 | 0.674 | 0.667 |
| real_found | 29 | 28 | 29 | 29 | 28 |
| noise_flagged | 14 | 14 | 14 | 14 | 14 |
| labelled_real | 45 | 45 | 45 | 45 | 45 |
| recall_labelled | 0.644 | 0.622 | 0.644 | 0.644 | 0.622 |
| lead_days_real | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

## By category: hold rate (judged flags), label precision (labelled terms)

| category | baseline | generic_hn | wiki_log | families | all_on |
|---|---:|---:|---:|---:|---:|
| activities_hobbies | 0.125 (n=8) | 0.125 (n=8) | 0.125 (n=8) | 0.125 (n=8) | 0.125 (n=8) |
| collectibles_toys | 0.231 (n=13), prec 1.0 (n=4) | 0.214 (n=14), prec 1.0 (n=4) | 0.267 (n=15), prec 1.0 (n=4) | 0.231 (n=13), prec 1.0 (n=4) | 0.25 (n=16), prec 1.0 (n=4) |
| fashion_beauty | 0.25 (n=8), prec 1.0 (n=1) | 0.25 (n=8), prec 1.0 (n=1) | 0.2 (n=10), prec 1.0 (n=1) | 0.25 (n=8), prec 1.0 (n=1) | 0.2 (n=10), prec 1.0 (n=1) |
| food_desserts | 0.0 (n=6), prec 0.33 (n=3) | 0.0 (n=6), prec 0.33 (n=3) | 0.0 (n=6), prec 0.33 (n=3) | 0.0 (n=6), prec 0.33 (n=3) | 0.0 (n=6), prec 0.33 (n=3) |
| games | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) |
| media_entertainment | 0.5 (n=6) | 0.5 (n=6) | 0.5 (n=6) | 0.5 (n=6) | 0.5 (n=6) |
| memes_formats | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) |
| memes_internet | 0.0 (n=20), prec 0.0 (n=10) | 0.0 (n=20), prec 0.0 (n=10) | 0.0 (n=20), prec 0.0 (n=10) | 0.0 (n=20), prec 0.0 (n=10) | 0.0 (n=20), prec 0.0 (n=10) |
| tech_gadgets | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) |
| tech_news | 0.243 (n=70), prec 0.95 (n=19) | 0.281 (n=57), prec 0.94 (n=18) | 0.243 (n=70), prec 0.95 (n=19) | 0.243 (n=70), prec 0.95 (n=19) | 0.281 (n=57), prec 0.94 (n=18) |

## generic_hn vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 5 terms (0 of 4 judged held): archive, browser, crypto, cyber, vulnerability
- labelled real but dropped (missed): crypto
- added and labelled real: none; labelled noise: none

## wiki_log vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 0 terms (0 of 0 judged held): 
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## families vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 0 terms (0 of 0 judged held): 
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## all_on vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 5 terms (0 of 4 judged held): archive, browser, crypto, cyber, vulnerability
- labelled real but dropped (missed): crypto
- added and labelled real: none; labelled noise: none

Small samples: treat differences under ~5 points of hold rate on n < 100 as noise, and a change whose sign differs between the first and second half as unproven. `held` is a persistence proxy, not ground truth (docs/evaluation-guide.md).
