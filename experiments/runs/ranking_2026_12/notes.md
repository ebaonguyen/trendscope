# Ranking experiments, Dec 25 2026

**Round 1 (`ranking_2026_12`): rejected.** Dropping the "new" bonus and scoring post sources on sqrt(G2) moved
rank_auc 0.496 -> 0.523 (31 real, 9-11 noise); the rule asked for +0.05.

- "Held-out" labels (off the baseline board) were first compared including terms a filter already rejects:
  0.353 -> 0.360 (24 real, 63 noise). Without those: 0.427 -> 0.452 (22 real, 43 noise). No clear change either way.

**What the labels show** (terms never rejected, best score, real vs noise AUC): the score separates them on Hacker
News (0.77; 24 real, 19 noise) and not at all on Bluesky (0.49; 14 real, 26 noise). Bluesky terms also outscore
Hacker News ones, so its noise lands on top. Word commonness separates both (0.73 and 0.68).

**Round 2 (`ranking_rarity_2026_12`): not decided.** `rarity_50_counts` is the candidate: round 1's two changes
plus a cut of up to 50% for everyday single words from post sources.

- Board rank_auc 0.496 -> 0.573, top3_precision 0.867 -> 0.893, days with noise at #1 3 -> 1, no real term lost.
- On the 31 real and 9 noise terms on both boards the paired gain is 0.459 -> 0.573, 95% [-0.043, +0.269]: not proven.
- Off-board terms 0.427 -> 0.640, 95% [+0.116, +0.327] (22 real, 43 noise).
- All of it is in-sample: the word-commonness idea came from reading these labels.
- Flags that held aren't ranked higher by either model (0.436 vs 0.418): the score's order doesn't predict lasting.

**Blind test, fixed before any answer:** `ranking_rarity_2026_12/blind_terms.csv`, 41 terms without a verdict: 27 on
either model's board after same-story folding, plus 14 the model scored but didn't show (every Hacker News one, 11
Bluesky; random seed 25 caps each source at 12). Adopt `rarity_50_counts` only if its real-vs-noise AUC on these is above the
baseline's and the pooled gain (old board labels + these) has a 95% interval above 0. Otherwise keep production.
YouTube, 0 real of 3 labelled so far, gets its first real test here.
