# Experiment example_g2_gate

**Hypothesis:** Lowering the G2 gate for post sources from p < 0.001 (10.83) to p < 0.01 (6.63) admits more real post-source trends without lowering the share of flags that hold their rise.

Range 2026-11-24 to 2026-12-16, horizon 7 days, code 847793e+dirty, data 733f7c96bab9a671.

| metric | baseline | g2_p01 |
|---|---:|---:|
| flags | 201 | 238 |
| unique_terms | 65 | 82 |
| avg_board | 8.7 | 10.3 |
| held_judged | 163 | 195 |
| hold_rate | 0.362 | 0.323 |
| hold_first_half | 0.412 | 0.376 |
| hold_second_half | 0.288 | 0.244 |
| turnover_overlap | 0.536 | 0.492 |
| one_day_terms | 0.308 | 0.341 |
| spike_flags | 0.144 | 0.139 |
| labelled | 48 | 54 |
| precision | 0.708 | 0.667 |
| labelled_real | 45 | 45 |
| recall_labelled | 0.756 | 0.8 |

## Hold rate by category (judged flags)

| category | baseline | g2_p01 |
|---|---:|---:|
| collectibles_toys | 0.417 (n=24) | 0.4 (n=25) |
| fashion_beauty | 0.786 (n=14) | 0.733 (n=15) |
| food_desserts | 0.385 (n=13) | 0.312 (n=16) |
| games | 0.0 (n=4) | 0.0 (n=4) |
| memes_internet | 0.048 (n=21) | 0.048 (n=21) |
| tech_gadgets | 0.739 (n=23) | 0.739 (n=23) |
| tech_news | 0.234 (n=64) | 0.209 (n=91) |

## g2_p01 vs baseline

- **added** 17 terms (1 of 15 judged held): black friday, chrome, claude code, compute, frontier, gta, hackers, harness, huang's, lego, mcp, pastries, showcase, stuffing, tesla, verified, vibe
- **dropped** 0 terms (0 of 0 judged held): 
- labelled real but dropped (missed): none
- added and labelled real: claude code, gta; labelled noise: showcase, verified

Small samples: treat differences under ~5 points of hold rate on n < 100 as noise, and a change whose sign differs between the first and second half as unproven. `held` is a persistence proxy, not ground truth (docs/evaluation-guide.md).
