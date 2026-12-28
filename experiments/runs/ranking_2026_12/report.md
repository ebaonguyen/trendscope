# Experiment ranking_2026_12

**Hypothesis:** A labelled-real term outranks a labelled-noise term about half the time. Two parts of the score reward thin evidence. (1) score_z compares a 3-day mean of shares with a daily spread, so a small sample on a short, empty baseline maxes it out (yarn: z 10, but G2 15, i.e. 3.9 standard errors on the counts). sqrt(G2) is the same kind of number computed from the counts. (2) The 1.15 "new" bonus goes to every term of a source that just finished warming up (known weakness 9). Fixing both raises rank_auc without losing real terms.

Range 2026-11-24 to 2026-12-24, horizon 7 days, code 26e6ba9, data 0a1dfb65b1d4a389.

| metric | baseline | no_novelty | counts_z | counts_z_no_novelty |
|---|---:|---:|---:|---:|
| flags | 245 | 245 | 243 | 243 |
| unique_terms | 102 | 103 | 96 | 96 |
| avg_board | 7.9 | 7.9 | 7.8 | 7.8 |
| held_judged | 139 | 139 | 139 | 139 |
| hold_rate | 0.281 | 0.281 | 0.281 | 0.281 |
| hold_first_half | 0.243 | 0.243 | 0.243 | 0.243 |
| hold_second_half | 0.406 | 0.406 | 0.406 | 0.406 |
| board_overlap | 0.38 | 0.38 | 0.39 | 0.39 |
| one_day_terms | 0.363 | 0.379 | 0.312 | 0.312 |
| spike_flags | 0.2 | 0.2 | 0.193 | 0.193 |
| labelled | 50 | 51 | 48 | 48 |
| precision | 0.62 | 0.627 | 0.646 | 0.646 |
| real_found | 31 | 32 | 31 | 31 |
| noise_flagged | 11 | 11 | 9 | 9 |
| rank_auc | 0.496 | 0.506 | 0.491 | 0.523 |
| rank_auc_low | 0.305 | 0.304 | 0.301 | 0.333 |
| rank_auc_high | 0.677 | 0.688 | 0.677 | 0.706 |
| top3_precision | 0.867 | 0.867 | 0.869 | 0.869 |
| top1_noise | 3 | 3 | 1 | 1 |
| labelled_real | 49 | 49 | 49 | 49 |
| recall_labelled | 0.633 | 0.653 | 0.633 | 0.633 |
| lead_days_real | 0.0 | 0.0 | 0.0 | 0.0 |

## By category: hold rate (judged flags), label precision (labelled terms)

| category | baseline | no_novelty | counts_z | counts_z_no_novelty |
|---|---:|---:|---:|---:|
| activities_hobbies | 0.25 (n=12), prec 0.0 (n=1) | 0.25 (n=12), prec 0.0 (n=1) | 0.25 (n=12), prec 0.0 (n=1) | 0.25 (n=12), prec 0.0 (n=1) |
| collectibles_toys | 0.25 (n=16), prec 0.67 (n=6) | 0.25 (n=16), prec 0.67 (n=6) | 0.25 (n=16), prec 0.67 (n=6) | 0.25 (n=16), prec 0.67 (n=6) |
| fashion_beauty | 0.385 (n=13), prec 1.0 (n=2) | 0.385 (n=13), prec 1.0 (n=2) | 0.385 (n=13), prec 1.0 (n=2) | 0.385 (n=13), prec 1.0 (n=2) |
| food_desserts | 0.25 (n=8), prec 0.25 (n=4) | 0.25 (n=8), prec 0.25 (n=4) | 0.25 (n=8), prec 0.25 (n=4) | 0.25 (n=8), prec 0.25 (n=4) |
| games | 0.0 (n=11), prec 0.4 (n=10) | 0.0 (n=11), prec 0.45 (n=11) | 0.0 (n=11), prec 0.5 (n=8) | 0.0 (n=11), prec 0.5 (n=8) |
| media_entertainment | 0.5 (n=6), prec 0.0 (n=1) | 0.5 (n=6), prec 0.0 (n=1) | 0.5 (n=6), prec 0.0 (n=1) | 0.5 (n=6), prec 0.0 (n=1) |
| memes_formats | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) |
| memes_internet | None (n=0), prec 0.0 (n=1) | None (n=0), prec 0.0 (n=1) | None (n=0), prec 0.0 (n=1) | None (n=0), prec 0.0 (n=1) |
| tech_gadgets | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) | 1.0 (n=1), prec 1.0 (n=1) |
| tech_news | 0.294 (n=68), prec 0.79 (n=24) | 0.294 (n=68), prec 0.79 (n=24) | 0.294 (n=68), prec 0.79 (n=24) | 0.294 (n=68), prec 0.79 (n=24) |

## no_novelty vs baseline

- **added** 2 terms (0 of 0 judged held): game funnyvideo, gta
- **dropped** 1 terms (0 of 0 judged held): rose bruno
- labelled real but dropped (missed): none
- added and labelled real: gta; labelled noise: none

## counts_z vs baseline

- **added** 12 terms (0 of 0 judged held): battery up's, bruno mars, charged neo, cool game, game played, level phone, neo battery, phone charged, played rose, viralshort game, win cool, win girl
- **dropped** 18 terms (0 of 0 judged held): bruno apt, bulli comedy, chhotu dada, comedy roblox, franklin gta, gameplay ros, gana train, gta avengers, ibran sakura, mandanna, music ibran, played sakura, rashmika, rashmikamandanna, roblox gana, ros bruno, shortsfunny videogame, train chhotu
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## counts_z_no_novelty vs baseline

- **added** 13 terms (0 of 0 judged held): battery up's, bruno mars, charged neo, cool game, game funnyvideo, game played, level phone, neo battery, phone charged, played rose, viralshort game, win cool, win girl
- **dropped** 19 terms (0 of 0 judged held): bruno apt, bulli comedy, chhotu dada, comedy roblox, franklin gta, funnyvideo gameplay, gameplay ros, gana train, gta avengers, ibran sakura, mandanna, music ibran, played sakura, rashmika, rashmikamandanna, roblox gana, ros bruno, shortsfunny videogame, train chhotu
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

Small samples: treat differences under ~5 points of hold rate on n < 100 as noise, and a change whose sign differs between the first and second half as unproven. `held` is a persistence proxy, not ground truth (docs/evaluation-guide.md).
