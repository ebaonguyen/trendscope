# Experiment copied_posts_2026_12

**Hypothesis:** Scores, the support bar and G2 count every account as independent evidence, so accounts pasting one text (Bluesky chain posts) look like a new trend from a zero baseline and top the board. Rejecting terms whose recent posts have fewer distinct texts than half their accounts raises label precision and ranking without losing terms labelled real.

Range 2026-11-24 to 2026-12-20, horizon 7 days, code ff1c8a1+dirty, data ade79c0a04756bb3.

| metric | baseline | share_30 | share_50 | share_60 | share_50_with_hn | share_65_with_hn |
|---|---:|---:|---:|---:|---:|---:|
| flags | 180 | 157 | 155 | 155 | 155 | 154 |
| unique_terms | 66 | 58 | 56 | 56 | 56 | 56 |
| avg_board | 6.7 | 5.8 | 5.7 | 5.7 | 5.7 | 5.7 |
| held_judged | 146 | 127 | 125 | 125 | 125 | 125 |
| hold_rate | 0.226 | 0.252 | 0.256 | 0.256 | 0.256 | 0.256 |
| hold_first_half | 0.239 | 0.252 | 0.257 | 0.257 | 0.257 | 0.257 |
| hold_second_half | 0.189 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 |
| board_overlap | 0.4 | 0.39 | 0.4 | 0.4 | 0.4 | 0.39 |
| one_day_terms | 0.288 | 0.31 | 0.286 | 0.286 | 0.286 | 0.304 |
| spike_flags | 0.178 | 0.127 | 0.129 | 0.129 | 0.129 | 0.13 |
| labelled | 42 | 34 | 32 | 32 | 32 | 32 |
| precision | 0.667 | 0.824 | 0.875 | 0.875 | 0.875 | 0.875 |
| real_found | 28 | 28 | 28 | 28 | 28 | 28 |
| noise_flagged | 14 | 6 | 4 | 4 | 4 | 4 |
| rank_auc | 0.342 | 0.655 | 0.5 | 0.5 | 0.5 | 0.5 |
| rank_auc_low | 0.14 | 0.393 | 0.232 | 0.232 | 0.232 | 0.232 |
| rank_auc_high | 0.556 | 0.887 | 0.777 | 0.777 | 0.777 | 0.777 |
| top3_precision | 0.714 | 0.938 | 0.938 | 0.938 | 0.938 | 0.939 |
| top1_noise | 6 | 2 | 2 | 2 | 2 | 2 |
| labelled_real | 45 | 45 | 45 | 45 | 45 | 45 |
| recall_labelled | 0.622 | 0.622 | 0.622 | 0.622 | 0.622 | 0.622 |
| lead_days_real | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

## By category: hold rate (judged flags), label precision (labelled terms)

| category | baseline | share_30 | share_50 | share_60 | share_50_with_hn | share_65_with_hn |
|---|---:|---:|---:|---:|---:|---:|
| activities_hobbies | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) |
| collectibles_toys | 0.25 (n=16), prec 1.0 (n=4) | 0.25 (n=16), prec 1.0 (n=4) | 0.25 (n=16), prec 1.0 (n=4) | 0.25 (n=16), prec 1.0 (n=4) | 0.25 (n=16), prec 1.0 (n=4) | 0.25 (n=16), prec 1.0 (n=4) |
| fashion_beauty | 0.2 (n=10), prec 1.0 (n=1) | 0.2 (n=10), prec 1.0 (n=1) | 0.2 (n=10), prec 1.0 (n=1) | 0.2 (n=10), prec 1.0 (n=1) | 0.2 (n=10), prec 1.0 (n=1) | 0.2 (n=10), prec 1.0 (n=1) |
| food_desserts | 0.143 (n=7), prec 0.33 (n=3) | 0.143 (n=7), prec 0.33 (n=3) | 0.143 (n=7), prec 0.33 (n=3) | 0.143 (n=7), prec 0.33 (n=3) | 0.143 (n=7), prec 0.33 (n=3) | 0.143 (n=7), prec 0.33 (n=3) |
| games | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) | 0.0 (n=11), prec 0.8 (n=5) |
| media_entertainment | 0.5 (n=6) | 0.5 (n=6) | 0.5 (n=6) | 0.5 (n=6) | 0.5 (n=6) | 0.5 (n=6) |
| memes_formats | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) |
| memes_internet | 0.048 (n=21), prec 0.0 (n=10) | 0.0 (n=2), prec 0.0 (n=2) | - | - | - | - |
| tech_gadgets | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) |
| tech_news | 0.293 (n=58), prec 0.94 (n=18) | 0.293 (n=58), prec 0.94 (n=18) | 0.293 (n=58), prec 0.94 (n=18) | 0.293 (n=58), prec 0.94 (n=18) | 0.293 (n=58), prec 0.94 (n=18) | 0.293 (n=58), prec 0.94 (n=18) |

## share_30 vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 8 terms (1 of 8 judged held): aesthetic plushie, character aesthetic, drop plushie, horrible december, pinterest sees, plushie color, plushie colour, sees character
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## share_50 vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 10 terms (1 of 10 judged held): aesthetic plushie, character aesthetic, drop plushie, drop random, horrible december, pinterest sees, plushie color, plushie colour, random meme, sees character
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## share_60 vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 10 terms (1 of 10 judged held): aesthetic plushie, character aesthetic, drop plushie, drop random, horrible december, pinterest sees, plushie color, plushie colour, random meme, sees character
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## share_50_with_hn vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 10 terms (1 of 10 judged held): aesthetic plushie, character aesthetic, drop plushie, drop random, horrible december, pinterest sees, plushie color, plushie colour, random meme, sees character
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## share_65_with_hn vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 10 terms (1 of 10 judged held): aesthetic plushie, character aesthetic, drop plushie, drop random, horrible december, pinterest sees, plushie color, plushie colour, random meme, sees character
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

Small samples: treat differences under ~5 points of hold rate on n < 100 as noise, and a change whose sign differs between the first and second half as unproven. `held` is a persistence proxy, not ground truth (docs/evaluation-guide.md).
