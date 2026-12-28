# Experiment tags_and_words_2026_12

**Hypothesis:** Every YouTube term Eric marked noise except two sits in a block of tags pasted under unrelated videos and almost never in a title (0-3% of videos), while terms marked real are in 21%+ of titles. Requiring 10% removes them without losing a real term. On Hacker News, phrases made only of everyday words ("internet friends") skip the word check that single words get; checking them removes noise that names no event, entity or thing.

Range 2026-11-24 to 2026-12-27, horizon 7 days, code 56d5f21+dirty, data e9db5015ae90257a.

| metric | baseline | titles_10 | titles_05 | titles_20 | phrases | phrases_zipf_3 | titles_10_phrases | titles_10_names_only | titles_10_names_only_zipf_3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| flags | 249 | 202 | 208 | 196 | 249 | 248 | 202 | 195 | 194 |
| unique_terms | 98 | 71 | 76 | 67 | 98 | 97 | 71 | 67 | 66 |
| avg_board | 7.5 | 6.1 | 6.3 | 5.9 | 7.5 | 7.5 | 6.1 | 5.9 | 5.9 |
| held_judged | 138 | 138 | 138 | 138 | 138 | 138 | 138 | 131 | 131 |
| hold_rate | 0.319 | 0.319 | 0.319 | 0.319 | 0.319 | 0.319 | 0.319 | 0.321 | 0.321 |
| hold_first_half | 0.27 | 0.27 | 0.27 | 0.27 | 0.27 | 0.27 | 0.27 | 0.258 | 0.258 |
| hold_second_half | 0.447 | 0.447 | 0.447 | 0.447 | 0.447 | 0.447 | 0.447 | 0.5 | 0.5 |
| board_overlap | 0.39 | 0.4 | 0.39 | 0.4 | 0.39 | 0.39 | 0.4 | 0.41 | 0.41 |
| one_day_terms | 0.337 | 0.282 | 0.316 | 0.269 | 0.337 | 0.33 | 0.282 | 0.284 | 0.273 |
| spike_flags | 0.104 | 0.129 | 0.125 | 0.112 | 0.104 | 0.105 | 0.129 | 0.133 | 0.134 |
| labelled | 41 | 40 | 40 | 40 | 41 | 41 | 40 | 36 | 36 |
| precision | 0.707 | 0.75 | 0.75 | 0.75 | 0.707 | 0.707 | 0.75 | 0.778 | 0.778 |
| real_found | 29 | 30 | 30 | 30 | 29 | 29 | 30 | 28 | 28 |
| noise_flagged | 6 | 4 | 4 | 4 | 6 | 6 | 4 | 2 | 2 |
| rank_auc | 0.517 | 0.6 | 0.6 | 0.6 | 0.517 | 0.517 | 0.6 | 0.732 | 0.732 |
| rank_auc_low | 0.293 | 0.35 | 0.35 | 0.35 | 0.293 | 0.293 | 0.35 | 0.357 | 0.357 |
| rank_auc_high | 0.741 | 0.85 | 0.85 | 0.85 | 0.741 | 0.741 | 0.85 | 1.0 | 1.0 |
| top3_precision | 0.93 | 0.93 | 0.93 | 0.93 | 0.93 | 0.93 | 0.93 | 1.0 | 1.0 |
| top1_noise | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| labelled_real | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 |
| recall_labelled | 0.558 | 0.577 | 0.577 | 0.577 | 0.558 | 0.558 | 0.577 | 0.538 | 0.538 |
| lead_days_real | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

## By category: hold rate (judged flags), label precision (labelled terms)

| category | baseline | titles_10 | titles_05 | titles_20 | phrases | phrases_zipf_3 | titles_10_phrases | titles_10_names_only | titles_10_names_only_zipf_3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| activities_hobbies | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) | 0.25 (n=12) |
| collectibles_toys | 0.312 (n=16), prec 0.67 (n=6) | 0.312 (n=16), prec 0.67 (n=6) | 0.312 (n=16), prec 0.67 (n=6) | 0.312 (n=16), prec 0.67 (n=6) | 0.312 (n=16), prec 0.67 (n=6) | 0.312 (n=16), prec 0.67 (n=6) | 0.312 (n=16), prec 0.67 (n=6) | 0.312 (n=16), prec 0.67 (n=6) | 0.312 (n=16), prec 0.67 (n=6) |
| fashion_beauty | 0.438 (n=16), prec 1.0 (n=2) | 0.438 (n=16), prec 1.0 (n=2) | 0.438 (n=16), prec 1.0 (n=2) | 0.438 (n=16), prec 1.0 (n=2) | 0.438 (n=16), prec 1.0 (n=2) | 0.438 (n=16), prec 1.0 (n=2) | 0.438 (n=16), prec 1.0 (n=2) | 0.438 (n=16), prec 1.0 (n=2) | 0.438 (n=16), prec 1.0 (n=2) |
| food_desserts | 0.6 (n=5), prec 0.5 (n=2) | 0.6 (n=5), prec 0.5 (n=2) | 0.6 (n=5), prec 0.5 (n=2) | 0.6 (n=5), prec 0.5 (n=2) | 0.6 (n=5), prec 0.5 (n=2) | 0.6 (n=5), prec 0.5 (n=2) | 0.6 (n=5), prec 0.5 (n=2) | 0.6 (n=5), prec 0.5 (n=2) | 0.6 (n=5), prec 0.5 (n=2) |
| games | None (n=0), prec 0.0 (n=2) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 0.0 (n=2) | None (n=0), prec 0.0 (n=2) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) |
| media_entertainment | 0.5 (n=6), prec 0.5 (n=2) | 0.5 (n=6), prec 0.5 (n=2) | 0.5 (n=6), prec 0.5 (n=2) | 0.5 (n=6), prec 0.5 (n=2) | 0.5 (n=6), prec 0.5 (n=2) | 0.5 (n=6), prec 0.5 (n=2) | 0.5 (n=6), prec 0.5 (n=2) | 0.5 (n=6), prec 0.5 (n=2) | 0.5 (n=6), prec 0.5 (n=2) |
| memes_formats | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) | 0.25 (n=4) |
| memes_internet | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) | None (n=0), prec 1.0 (n=1) |
| tech_gadgets | 0.5 (n=2), prec 1.0 (n=1) | 0.5 (n=2), prec 1.0 (n=1) | 0.5 (n=2), prec 1.0 (n=1) | 0.5 (n=2), prec 1.0 (n=1) | 0.5 (n=2), prec 1.0 (n=1) | 0.5 (n=2), prec 1.0 (n=1) | 0.5 (n=2), prec 1.0 (n=1) | 0.5 (n=2), prec 1.0 (n=1) | 0.5 (n=2), prec 1.0 (n=1) |
| tech_news | 0.273 (n=77), prec 0.76 (n=25) | 0.273 (n=77), prec 0.76 (n=25) | 0.273 (n=77), prec 0.76 (n=25) | 0.273 (n=77), prec 0.76 (n=25) | 0.273 (n=77), prec 0.76 (n=25) | 0.273 (n=77), prec 0.76 (n=25) | 0.273 (n=77), prec 0.76 (n=25) | 0.271 (n=70), prec 0.81 (n=21) | 0.271 (n=70), prec 0.81 (n=21) |
| trending | None (n=0) | - | - | - | None (n=0) | None (n=0) | - | - | - |

## titles_10 vs baseline

- **added** 5 terms (0 of 0 judged held): avengers, dada, gta, shortsfeed, sonic
- **dropped** 32 terms (0 of 0 judged held): anythingbutghosts, apt official, bhoot wala, bruno apt, bruno mars, bulli comedy, cartoon sonic, chhotu dada, comedy roblox, cool game, franklin gta, funnyvideo finger, funnyvideo gameplay, game bhoot, game funnyvideo, game played, gameplay finger, mars apt, official music, played rose, played sakura, rider finger, roblox gana, rose bruno, runner up's ...
- labelled real but dropped (missed): none
- added and labelled real: gta; labelled noise: none

## titles_05 vs baseline

- **added** 8 terms (0 of 0 judged held): avengers, dada, funnyvideo, gta, shortsfeed, sonic, videogame, viralshort
- **dropped** 30 terms (0 of 0 judged held): apt official, bhoot wala, bruno apt, bruno mars, bulli comedy, cartoon sonic, chhotu dada, comedy roblox, cool game, franklin gta, funnyvideo finger, funnyvideo gameplay, game bhoot, game funnyvideo, game played, gameplay finger, mars apt, played rose, played sakura, rider finger, roblox gana, rose bruno, runner up's, sakura cartoon, shortsfunny videogame ...
- labelled real but dropped (missed): none
- added and labelled real: gta; labelled noise: none

## titles_20 vs baseline

- **added** 5 terms (0 of 0 judged held): avengers, gta, rashmika mandanna, shortsfeed, sonic
- **dropped** 36 terms (0 of 0 judged held): anythingbutghosts, apt official, bhoot wala, bruno apt, bruno mars, bulli comedy, cartoon sonic, chhotu dada, comedy roblox, cool game, franklin gta, funnyvideo finger, funnyvideo gameplay, game bhoot, game funnyvideo, game played, gameplay finger, mandanna, mars apt, official music, played rose, played sakura, rashmika, rashmikamandanna, rider finger ...
- labelled real but dropped (missed): none
- added and labelled real: gta; labelled noise: none

## phrases vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 0 terms (0 of 0 judged held): 
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## phrases_zipf_3 vs baseline

- **added** 0 terms (0 of 0 judged held): 
- **dropped** 1 terms (0 of 0 judged held): compiler
- labelled real but dropped (missed): none
- added and labelled real: none; labelled noise: none

## titles_10_phrases vs baseline

- **added** 5 terms (0 of 0 judged held): avengers, dada, gta, shortsfeed, sonic
- **dropped** 32 terms (0 of 0 judged held): anythingbutghosts, apt official, bhoot wala, bruno apt, bruno mars, bulli comedy, cartoon sonic, chhotu dada, comedy roblox, cool game, franklin gta, funnyvideo finger, funnyvideo gameplay, game bhoot, game funnyvideo, game played, gameplay finger, mars apt, official music, played rose, played sakura, rider finger, roblox gana, rose bruno, runner up's ...
- labelled real but dropped (missed): none
- added and labelled real: gta; labelled noise: none

## titles_10_names_only vs baseline

- **added** 5 terms (0 of 0 judged held): avengers, dada, gta, shortsfeed, sonic
- **dropped** 36 terms (1 of 4 judged held): anythingbutghosts, apt official, bhoot wala, bruno apt, bruno mars, bulli comedy, cartoon sonic, chhotu dada, comedy roblox, cool game, discrete, encryption, franklin gta, funnyvideo finger, funnyvideo gameplay, game bhoot, game funnyvideo, game played, gameplay finger, internet friends, mars apt, official music, played rose, played sakura, rider finger ...
- labelled real but dropped (missed): encryption, satellites
- added and labelled real: gta; labelled noise: none

## titles_10_names_only_zipf_3 vs baseline

- **added** 5 terms (0 of 0 judged held): avengers, dada, gta, shortsfeed, sonic
- **dropped** 37 terms (1 of 4 judged held): anythingbutghosts, apt official, bhoot wala, bruno apt, bruno mars, bulli comedy, cartoon sonic, chhotu dada, comedy roblox, compiler, cool game, discrete, encryption, franklin gta, funnyvideo finger, funnyvideo gameplay, game bhoot, game funnyvideo, game played, gameplay finger, internet friends, mars apt, official music, played rose, played sakura ...
- labelled real but dropped (missed): encryption, satellites
- added and labelled real: gta; labelled noise: none

Small samples: treat differences under ~5 points of hold rate on n < 100 as noise, and a change whose sign differs between the first and second half as unproven. `held` is a persistence proxy, not ground truth (docs/evaluation-guide.md).
