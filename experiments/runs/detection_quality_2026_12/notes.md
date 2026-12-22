# Detection quality pass, Dec 2026: results and recommendation

Spec: `experiments/specs/detection_quality_2026_12.yaml`. Replay Nov 24 – Dec 19, horizon 7, labels as of Dec 20
(45 real / 27 noise / 4 too_late). Full table: `report.md`; Dec 20 run (as of Dec 19) before/after: `dec20_before_after.md`.

## Root causes
1. **HN generic words.** HN is one category, so `category_specific` never runs on it; only Zipf ≥ 4 drops common
   words, and "archive" (3.98), "muse" (3.59) sit just below. On the Dec 19 board, though, 3 of the 4 HN terms are
   specific: skydive (OpenAI Skydive, labelled real), internet friends (xkcd #3338), muse (Meta's Muse models,
   capitalized in 100% of mentions). "archive" was ~45% Anna's Archive shutdown, the rest unrelated.
2. **Wikipedia z ≈ 178,000.** Top-1000 breakouts: days off the list were filled with 0 (they're censored below a
   ~7,500-view cutoff), std = 0, floor 0.5 → z = 89,081 / 0.5. 438 of 1,474 breakouts had z > 1,000 on Dec 19.
   The watchlist z was never extreme (max 0.6) because `min_level: 100` keeps tiny pages out.
3. **Zero confirmations.** Coverage: only 5 sources were scored on Dec 19 (Bluesky, HN, Wikipedia, Google Trends,
   GDELT); YouTube, Mastodon, Imgflip, Roblox, Steam and charts are warming up (3-8 of 10 days); Reddit and Twitch
   never collected. The three watchlist sources only follow seed terms. Naming was a secondary cause (Wikipedia
   "(company)" suffixes, Roblox "[tags]"/emoji). Thresholds weren't lowered. Near-miss: "internet friends" had 22
   Mastodon accounts (#internetfriends) on Dec 17, unscored because Mastodon is warming up.

## Results (Nov 24 – Dec 19)
| metric | baseline | all_on |
|---|---:|---:|
| flags / unique terms | 182 / 68 | 172 / 63 |
| hold rate (judged) | 0.185 (n=146) | 0.196 (n=138) |
| label precision | 0.674 (29 real / 43) | 0.667 (28 real / 42) |
| recall on labelled real | 0.644 | 0.622 |
| one-day terms | 0.279 | 0.270 |

- generic_hn dropped archive, browser, cyber, vulnerability, crypto; none of the 4 judged held their rise; crypto
  is labelled real (lost). No noise-labelled term was removed (the 2 HN noise labels in range, ssh and meta, are
  written as names). Hold rate +1 point is within noise. **Primary metric (precision) fell by one label.**
- wiki_log: same board terms; flags 182 → 186; breakout z max 178,163 → 26 (Dec 19).
- families: no change (no term had 2 rising sources in range), as expected.
- regress tier (Nov 30 – Dec 13 vs 9cfcc09): dropped crypto, vulnerability; hold 0.174 → 0.187; precision 0.657 → 0.647.

## Recommendation
Adopt wiki_log and families (no board loss, removes a statistical failure / a dependency). generic_hn: adopted
because the owner asked for it; the evidence is "removes words that don't hold, costs one labelled-real topic word
(crypto)". It cannot be shown to raise precision on 2 HN noise labels. Revisit after ~2 weeks of rejected_history
labels. Known gaps: ALL-CAPS acronyms (API, SSH) count as names; topic words spread over a multi-term story
(crypto + post-quantum + nsa) can look generic.
