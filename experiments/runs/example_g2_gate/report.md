# Experiment example_g2_gate

**Hypothesis:** Lowering the G2 gate for post sources from p < 0.001 (10.83) to p < 0.01 (6.63) admits more real post-source trends without lowering the share of flags that hold their rise.

Range 2026-11-24 to 2026-12-16, horizon 7 days, code fbfa0ac+dirty, data 733f7c96bab9a671.

| metric | baseline | g2_p01 |
|---|---:|---:|
| flags | 136 | 173 |
| unique_terms | 58 | 75 |
| avg_board | 5.9 | 7.5 |
| held_judged | 108 | 140 |
| hold_rate | 0.167 | 0.157 |
| hold_first_half | 0.262 | 0.247 |
| hold_second_half | 0.043 | 0.034 |
| board_overlap | 0.37 | 0.36 |
| one_day_terms | 0.345 | 0.373 |
| spike_flags | 0.213 | 0.191 |
| labelled | 42 | 48 |
| precision | 0.667 | 0.625 |
| real_found | 28 | 30 |
| noise_flagged | 14 | 16 |
| labelled_real | 45 | 45 |
| recall_labelled | 0.622 | 0.667 |
| lead_days_real | 0.0 | 0.0 |

## By category: hold rate (judged flags), label precision (labelled terms)

| category | baseline | g2_p01 |
|---|---:|---:|
| collectibles_toys | 0.231 (n=13), prec 1.0 (n=4) | 0.214 (n=14), prec 1.0 (n=4) |
| fashion_beauty | 0.0 (n=3), prec 1.0 (n=1) | 0.0 (n=4), prec 0.5 (n=2) |
| food_desserts | 0.0 (n=4), prec 0.0 (n=2) | 0.0 (n=7), prec 0.0 (n=3) |
| games | 0.0 (n=4), prec 0.8 (n=5) | 0.0 (n=4), prec 0.67 (n=6) |
| memes_internet | 0.0 (n=20), prec 0.0 (n=10) | 0.0 (n=20), prec 0.0 (n=10) |
| tech_gadgets | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) |
| tech_news | 0.234 (n=64), prec 0.95 (n=19) | 0.209 (n=91), prec 0.91 (n=22) |

## g2_p01 vs baseline

- **added** 17 terms (1 of 15 judged held): black friday, chrome, claude code, compute, frontier, gta, hackers, harness, huang's, lego, mcp, pastries, showcase, stuffing, tesla, verified, vibe
- **dropped** 0 terms (0 of 0 judged held): 
- labelled real but dropped (missed): none
- added and labelled real: claude code, gta; labelled noise: showcase, verified

Small samples: treat differences under ~5 points of hold rate on n < 100 as noise, and a change whose sign differs between the first and second half as unproven. `held` is a persistence proxy, not ground truth (docs/evaluation-guide.md).
