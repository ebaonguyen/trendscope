# Meme candidates: replay of Nov 26 to Dec 21, 2026

`python experiments/runs/meme_candidates_2026_12/evaluate.py` (about 70 s). Each day reads only posts already collected
by that day's run. Bluesky days before Dec 14 are reconstructed from its first run's backfill (`reconstructed`).

This is not an accuracy measurement. No labels exist, and the rules were adjusted while looking at Dec 17-22.

| Variant | Rows | Topics | Per day | Days with none |
|---|---:|---:|---:|---:|
| chosen | 15 | 9 | 0.58 | 16 |
| no breadth rule | 50 | 26 | 1.92 | 7 |
| two categories instead of three | 30 | 16 | 1.15 | 8 |
| looser rise test (G2 6.63) | 22 | 12 | 0.85 | 14 |
| no one-day-burst rule | 20 | 10 | 0.77 | 16 |

**What passed:** cranberry sauce, cyber monday, promosky, thegameawards, spyro, avengers doomsday, gta 5, gta vi,
phonk. These are mostly events, games and media, not memes. (`candidates.csv`)

**What each rule costs:** two categories would add "drop a plushie" (a chain post) but also hobby lobby, a film
trailer and game releases. The looser rise test adds "bete", "doesn t" and "meesho", none of them memes.

**Boom Clap** (36 channels on Dec 20, 39 on Dec 21) is rejected as `not_rising`: G2 8.4 and 9.0 against 10.83, with
5 and 6 days of history. It passes every other rule. The bar was left alone, because lowering it to admit the one
meme we already knew about would be fitting to the answer. Near misses are listed for this reason.

**First reason for rejection:** everyday 49, search phrase 44, narrow 35, one-day burst 21, not rising 11,
seasonal 7, copied 4. (`rejected.csv`)

**Next:** label candidates and rejections by hand, then test the breadth and version limits on days nobody tuned on.
