# Experiment ranking_rarity_2026_12

**Hypothesis:** The numbers can't tell "yarn" from "kirby": on Bluesky every part of the score is a coin flip between real and noise. What the noise has in common is that it's ordinary English (yarn, cranberry, remake, fest). Scaling one-word terms from post sources down by how common the word is (up to 25% or 50% at Zipf 4) puts named things first, without removing anything from the board.

Range 2026-11-24 to 2026-12-24, horizon 7 days, code 26e6ba9, data 0a1dfb65b1d4a389.

| metric | baseline | rarity_25 | rarity_50 | rarity_50_counts |
|---|---:|---:|---:|---:|
| flags | 245 | 244 | 241 | 243 |
| unique_terms | 102 | 102 | 99 | 96 |
| avg_board | 7.9 | 7.9 | 7.8 | 7.8 |
| held_judged | 139 | 138 | 137 | 139 |
| hold_rate | 0.281 | 0.283 | 0.277 | 0.281 |
| hold_first_half | 0.243 | 0.245 | 0.238 | 0.243 |
| hold_second_half | 0.406 | 0.406 | 0.406 | 0.406 |
| board_overlap | 0.38 | 0.38 | 0.38 | 0.39 |
| one_day_terms | 0.363 | 0.363 | 0.333 | 0.312 |
| spike_flags | 0.2 | 0.201 | 0.195 | 0.193 |
| labelled | 50 | 50 | 50 | 48 |
| precision | 0.62 | 0.62 | 0.62 | 0.646 |
| real_found | 31 | 31 | 31 | 31 |
| noise_flagged | 11 | 11 | 11 | 9 |
| rank_auc | 0.496 | 0.487 | 0.501 | 0.573 |
| rank_auc_low | 0.305 | 0.29 | 0.282 | 0.348 |
| rank_auc_high | 0.677 | 0.686 | 0.71 | 0.778 |
| top3_precision | 0.867 | 0.857 | 0.849 | 0.893 |
| top1_noise | 3 | 3 | 3 | 1 |
| labelled_real | 49 | 49 | 49 | 49 |
| recall_labelled | 0.633 | 0.633 | 0.633 | 0.633 |
| lead_days_real | 0.0 | 0.0 | 0.0 | 0.0 |

## By category: hold rate (judged flags), label precision (labelled terms)

| category | baseline | rarity_25 | rarity_50 | rarity_50_counts |
|---|---:|---:|---:|---:|
| activities_hobbies | 0.25 (n=12), prec 0.0 (n=1) | 0.25 (n=12), prec 0.0 (n=1) | 0.25 (n=12), prec 0.0 (n=1) | 0.25 (n=12), prec 0.0 (n=1) |
| collectibles_toys | 0.25 (n=16), prec 0.67 (n=6) | 0.25 (n=16), prec 0.67 (n=6) | 0.25 (n=16), prec 0.67 (n=6) | 0.25 (n=16), prec 0.67 (n=6) |
| fashion_beauty | 0.385 (n=13), prec 1.0 (n=2) | 0.385 (n=13), prec 1.0 (n=2) | 0.385 (n=13), prec 1.0 (n=2) | 0.385 (n=13), prec 1.0 (n=2) |
| food_desserts | 0.25 (n=8), prec 0.25 (n=4) | 0.25 (n=8), prec 0.25 (n=4) | 0.25 (n=8), prec 0.25 (n=4) | 0.25 (n=8), prec 0.25 (n=4) |
| games | 0.0 (n=11), prec 0.4 (n=10) | 0.0 (n=11), prec 0.4 (n=10) | 0.0 (n=11), prec 0.4 (n=10) | 0.0 (n=11), prec 0.5 (n=8) |
| media_entertainment | 0.5 (n=6), prec 0.0 (n=1) | 0.5 (n=6), prec 0.0 (n=1) | 0.5 (n=6), prec 0.0 (n=1) | 0.5 (n=6), prec 0.0 (n=1) |
| memes_formats | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) |
| memes_internet | None (n=0), prec 0.0 (n=1) | None (n=0), prec 0.0 (n=1) | None (n=0), prec 0.0 (n=1) | None (n=0), prec 0.0 (n=1) |
| tech_gadgets | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) |
| tech_news | 0.294 (n=68), prec 0.79 (n=24) | 0.299 (n=67), prec 0.79 (n=24) | 0.288 (n=66), prec 0.79 (n=24) | 0.294 (n=68), prec 0.79 (n=24) |

## rarity_25 vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 0 terms (0 of 0 judged held): 
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## rarity_50 vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 3 terms (0 of 0 judged held): mandanna, rashmika, rashmikamandanna
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## rarity_50_counts vs baseline

- **added** 13 terms (0 of 0 judged held): battery up's, bruno mars, charged neo, cool game, game funnyvideo, game played, level phone, neo battery, phone charged, played rose, viralshort game, win cool, win girl
- **dropped** 19 terms (0 of 0 judged held): bruno apt, bulli comedy, chhotu dada, comedy roblox, franklin gta, funnyvideo gameplay, gameplay ros, gana train, gta avengers, ibran sakura, mandanna, music ibran, played sakura, rashmika, rashmikamandanna, roblox gana, ros bruno, shortsfunny videogame, train chhotu
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

Small samples: treat differences under ~5 points of hold rate on n < 100 as noise, and a change whose sign differs between the first and second half as unproven. `held` is a persistence proxy, not ground truth (docs/evaluation-guide.md).
