# Tags and everyday words, Dec 28 2026

Asked by Eric: "a lot of the noise comes from just common words, rather than a specific event/entity/thing", and
remove Bluesky. Range Nov 24 to Dec 27, every label (`evaluate.py`, output in `evaluate.txt`), same-story rows folded.

| | Bluesky removed | + titles 10% | + names only, Zipf 3 (adopted) |
|---|---:|---:|---:|
| real / noise flagged | 26 / 16 | 27 / 13 | 26 / 10 |
| precision (real / marked, too_late included) | 0.51 (n=51) | 0.55 (n=49) | 0.58 (n=45) |
| top-3 precision | 0.76 | 0.76 | 0.82 |
| rank_auc | 0.57 [0.39, 0.73] | 0.58 [0.39, 0.77] | 0.56 [0.35, 0.77] |
| hold rate | 0.34 (n=131) | 0.34 (n=131) | 0.34 (n=125) |

- **Titles:** the 5% and 20% thresholds drop the same three noise terms. 20% puts "rashmika mandanna" (noise) back.
- **Phrases with the one-story exception:** no change. Zipf 3 with it: drops only "compiler" (noise).
- **Names only breaks the spec's "no real term lost" rule:** it loses "encryption". Adopted anyway because Eric asked
  for words that name nothing to go, and it removes "discrete" and "internet friends". To undo: `min_story_share: 0.6`.
- **Order isn't fixed.** rank_auc doesn't move. The gain is noise leaving the board, not real terms ranking higher.
- **In-sample:** the rules and the blocklist lines (box office, crochet, internet meme, shortsfeed) came from these
  labels. The table doesn't include the blocklist. YouTube has been scored since Dec 22 only.
- **Left:** warren buffett, meta, laravel, ssh, tls, pqc, terraform are names, so a word check can't catch them.
