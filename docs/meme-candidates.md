# Meme candidates

`trendscope/ml/memes.py` (Dagster asset `meme_candidates`; CLI `python -m trendscope.ml.memes [--as-of YYYY-MM-DD]
[--no-write]`). It reads `stg_posts`, writes two marts of its own and never changes the leaderboard, `trend_scores`
or any `detection` setting. Settings: `meme_candidates` in `config/sources.yaml`.

A candidate is a lead for a person to check. It is not a verified meme, and events, games and adverts can pass.

## Why it's separate from the leaderboard

The leaderboard scores each source, category and term on its own and rejects text that is mostly copied. A meme
breaks both rules: one phrase shows up in several categories, and copying is how a format spreads.

## Steps

1. **Phrases.** 2-4 word phrases, joined hashtags and rare single words, counted once per post. "#boomclap" and
   "boom clap" are one phrase. Tags and segments are never joined into a phrase.
2. **Rise.** Dunning G2 of account-days in the last 3 days against up to 28 days before, per source, all categories
   pooled. Days with under a quarter of the usual posts don't count as history.
3. **Topics.** Phrases sharing 80% of their accounts become one topic, led by the phrase in the most categories.
4. **Gates.** Each topic is `candidate`, `confirmed` (passes on 2+ sources) or `rejected`.

| Reason | Meaning | Setting |
|---|---|---|
| `search_artifact` | one of our own search phrases, so finding it proves nothing | `*.queries` in the config |
| `seasonal` | calendar phrase | `seasonal_words` |
| `everyday` | everyday words, a place name or a hashtag put on any video | blocklist, word frequency |
| `not_rising` | rise not significant; listed for tracked phrases and for near misses that fail nothing else | `min_g2`, `near_miss_g2` |
| `copied` | too few accounts outside the most copied text | `min_versions` |
| `one_day_burst` | nearly all accounts posted on one day | `min_active_days`, `max_day_share` |
| `narrow` | too few search categories | `min_categories` |

`confidence` is low with under 14 days of history or when over half the accounts used one text, high when 2+
sources pass, otherwise medium. It describes the evidence, not a measured chance of being right.

## Marts

- `meme_candidates`: latest day, one row per topic, with reasons, phrases and example posts.
- `meme_candidates_history`: one compact row per topic and day. Re-running a day replaces it.

A phrase with too few accounts, or no rise at all, isn't listed: there are thousands, and none came close.

## How well supported the rules are

There is no labelled set of memes to score against yet, so **accuracy is unknown**. The replay in
`experiments/runs/meme_candidates_2026_12/` shows what each rule changes, not whether it's right. The rules were
adjusted while looking at Dec 17-22, so those days can't be used as a test. The rise test and the topic overlap
reuse the leaderboard's values; the breadth, version and burst limits are judgement calls to revisit with labels.

## Known limits

- It only sees posts our searches return. A meme that shares no word with a search phrase stays invisible.
- "Categories" are our own search categories. A meme inside one of them (Roblox, gaming) is rejected as `narrow`.
- YouTube collection began on Dec 15, so its baselines are days long and every YouTube result is low confidence.
- Groups follow accounts, so channels that paste long tag lists can mix unrelated phrases in one topic.
- Sounds, images and video content aren't read, only titles, descriptions and tags.
