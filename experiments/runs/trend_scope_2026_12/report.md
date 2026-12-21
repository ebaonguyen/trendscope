# Trend scope evaluation, Dec 2026

Classifier: `trendscope/ml/scope.py` (method in `docs/trend-scope.md`). Reproduce with
`python experiments/runs/trend_scope_2026_12/evaluate.py` on a built warehouse (`cd dbt && dbt build`), ~95 s.

**Baseline**: the Dec 20 daily run (scores as of Dec 19, the frozen baseline in `experiments/baselines/2026-12-20/`)
and its leaderboard (6 terms). The frozen baseline holds signals, HN posts and Wikipedia top rows, not Roblox
snapshots or Bluesky/YouTube posts, so the classifier reads the warehouse limited to days <= as-of. Posts collected
on later runs with an earlier post date can leak in (Bluesky search returns recent posts, so the effect is small).

**Before / after**: there was no scope classification before, so "before" is the classifier with its safeguards
off (`naive`: every post naming a topic counts, no Roblox-context split, no everyday-word rule, no meaning check).
"After" is the shipped config (`guarded`).

## Counts (as of Dec 19)

| | naive | guarded |
|---|---:|---:|
| topics classified | 366 | 342 |
| roblox_native | 218 | 267 |
| broader_trend_adopted_by_roblox | 59 | 4 |
| cross_platform | 10 | 1 |
| emerging_unconfirmed | 79 | 70 |
| uncertain | 0 | 0 |
| topics with independent evidence on 2+ external platforms | 69 | 5 |
| Roblox-derived topics labelled cross-platform / adopted | 66 | 4 |

Guarded by kind: 15 formats `roblox_native` (plus single-game formats as `emerging_unconfirmed`), 217 games
`roblox_native`, 43 games `emerging_unconfirmed`, 35 topics `roblox_native`, 4 topics adopted by Roblox, and the 6
board terms (1 `cross_platform`, 5 `emerging_unconfirmed`). Dec 20: 283 / 5 / 0 / 61 (no board rows: the
committed leaderboard is as of Dec 19).

## What the safeguards remove (`naive_vs_guarded_dec19.csv`)

42 topics naive calls cross-platform or adopted that guarded doesn't. All are everyday words that match unrelated
posts (`egg`, `ball`, `football`, `engine`, `rivals`, `river`, `bed`, `toilet`, `potato`, `restaurant`, `empire`,
`block`, `ocean`, ...), Roblox games whose only outside mentions are Roblox content (`steal a brainrot`, `dandy
world`, `stand out`), or board words seen on one platform once the everyday rule applies (`archive`, `muse`). These
are the "trends incorrectly classified due to generic Roblox phrases": 42 with the naive rules, 0 that I found in the
guarded output (checked by reading every guarded cross-platform/adopted row and every emerging row with external
evidence, listed below). That is an inspection of one day, not a measured precision.

## Guarded cross-platform and adopted topics (actual data, Dec 19)

| topic | label, confidence | evidence | scores (cultural / Roblox / adoption) |
|---|---|---|---:|
| brainrot | adopted by Roblox, high | Bluesky 1,741 independent accounts, YouTube 99 (+72 Roblox-context), HN 3, Wikipedia (Brainrot, Italian brainrot), GDELT, Google Trends ("italian brainrot"); Roblox: Steal a Brainrot, 128k players | 100 / 30 / 18 |
| jujutsu | adopted by Roblox, high | AniList (Jujutsu Kaisen), YouTube (JJK anime posts); Roblox: Jujutsu Shenanigans, Jujutsu Ragdoll (144k players). Hacker News "Jujutsu" (the git-compatible VCS) rejected: 0% context overlap | 71 / 46 / 40 |
| attack on titan | adopted by Roblox, low | AniList entry, Bluesky 7 accounts; Roblox: Attack on Titan Revolution | 73 / 28 / 19 |
| huss | adopted by Roblox, medium | Google Trends "huss huss huss" (watched since Sep 20), Bluesky ("huss huss huss ... tiktok brainrot meme"); Roblox: Huss Valley (created Aug 31), Huss For Eggs (Nov 20), +1 Huss Per Click (Nov 24), 73k players. Order unknown: Huss Valley predates the Google Trends series | 36 / 60 / 57 |
| freeze dried candy | cross-platform, low (board) | Google Trends + GDELT; no Roblox games | 52 / 0 / 0 |

Dec 20 adds **backrooms** (adopted by Roblox, medium): the game "Backrooms: 1000+ Levels" was first tracked Dec 20;
Wikipedia ("Backrooms (film)") and Steam. Its Bluesky posts (about the film) were rejected by the meaning check
against the Roblox side, a conservative miss.

## Roblox-native examples (Dec 19)

* Formats: `... rp` (Brookhaven RP, Berry Avenue RP, LifeTogether RP, ...; 5 adopters, 762k players), `build a ...`
  (5 adopters), `+1 ...` (5), `... simulator` (10), `steal a ...` (Steal an Egg, Steal a Brainrot, Steal an Anime
  Pack; 3 adopters, 850k players). All `roblox_native`; "steal a car" news posts can't touch a format.
* Copycat theme: `egg` (Steal An Egg, Chop a Tree and Grow an Egg, Throw An Egg Into Space, Eat An Egg, Farm Egg
  Evolution; 5 adopters, 932k players), `roblox_native`, flagged as an everyday-word theme (hidden by default).
* Games with Roblox-only coverage outside Roblox: Grow a Garden and 99 Nights in the Forest (`roblox_native`,
  spread "shared outside Roblox as Roblox content": their YouTube/Bluesky posts all carry #roblox or a game title).
* Possible outward spread, not confirmed: Steal a Brainrot and Dandy's World have independent posts on Bluesky only
  (`emerging_unconfirmed`, one platform).

## Main leaderboard

Unchanged: the classifier runs after it and changes no score, rank or filter. Its 6 terms get scope labels:
freeze dried candy `cross_platform` (Google Trends + GDELT); skydive, internet friends, muse, archive (Hacker News
only) and stanley cup tumbler (Google Trends only) `emerging_unconfirmed`. A board restricted to cross-platform
topics would keep 1 of 6; that isn't switched on (it needs the owner's approval, decision 0003, and more days).

## Dynamics (Dec 19 -> Dec 20, `transitions_dec19_dec20.csv`)

13 topics changed label, all between `roblox_native` and `emerging_unconfirmed`: games crossing the 5,000-player
line either way (phone, purge, sanity, climb the leaderboard, for glory, juragan kosan, ...) and formats gaining a
second adopter (`raise a ...`, `clean the ...`). New topics appear as games are first tracked (backrooms).

## False positives found while building, and the fix

| case | cause | fix |
|---|---|---|
| `jujutsu` adopted via Hacker News | HN posts are about the Jujutsu VCS | meaning check: 0% of HN posts use the other platforms' context words |
| `fisch` (Roblox fishing game) cross-platform | single-word containment matched Wikipedia "Jedd Fisch" | no single-word containment on the Wikipedia top-1000 list; a game needs 2 platforms |
| `voxel` adopted by Roblox | art-style word on Steam tools and HN | `voxel`, `pixel`, `retro`, `lowpoly`, `8bit` added to `genre_words` |
| `backrooms` "Roblox first" | first Wikipedia top-1000 day is not the topic's first appearance | knowledge families mean "established elsewhere": no Roblox-first order |
| `huss` called Roblox-first | Google Trends history only starts Sep 20, after Huss Valley | order needs every counting platform to cover 14+ days before the game |
| `chop a ...` a Roblox-native format | one game with many players | formats need 2+ independent adopters |
| `stanley cup tumbler` cross-platform | Google Trends alone counted as an encyclopedic name | Google search is demand, not a knowledge family |

## Not measured

* Accuracy: no scope hand labels exist. `topics_dec19.csv` lists every topic with its evidence; labelling ~50 of
  them would give a first precision figure.
* Timing on real data: every adopted topic has `order unknown` because the Roblox games predate our external
  history (YouTube Nov 26, Bluesky search Aug 12, Google Trends Sep 20 for "huss huss huss").
* Creator-based copycat grouping: creators are collected from the next daily run on; all results above use title
  similarity.
