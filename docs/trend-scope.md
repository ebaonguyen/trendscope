# Trend scope: Roblox-native vs cross-platform

`trendscope/ml/scope.py` (Dagster asset `trend_scope`, run after the leaderboard; CLI `python -m trendscope.ml.scope
[--as-of YYYY-MM-DD] [--no-write]`). It never changes the leaderboard, `trend_scores` or any production scoring
setting: it reads them and writes its own marts. Thresholds live in `config/sources.yaml` under `scope:`.

Roblox games often mirror internet culture, but Roblox also has its own formats ("Steal a ..."), genres and copycat
waves that never leave the platform. High Roblox activity is not, by itself, evidence of cultural relevance. This
module separates the underlying topic from its platform manifestations and labels each topic by where independent
evidence for it exists.

## Data flow

```
stg_roblox_games ──► roblox_games(): one row per game: title, format, subject, players now / at window start,
                     created, creator (when collected)
                        │
                        ▼
candidate_topics(): formats ("steal a ..."), big games (1,000+ players), title phrases shared by 2+ independent
                    adopters or naming an encyclopedia/media entry, a big game's subject ("brainrot"),
                    today's leaderboard terms
                        │
stg_posts ──────────► post_mentions(): whole-word matches (plus #joinedform), Roblox marker, tracked titles named
fct_term_signals,  ─► level_matches(): Wikipedia (watchlist + top 1000), Google Trends, GDELT, charts, Steam, Twitch,
stg_wiki_top           Mastodon tags whose name is the topic
trend_scores ───────► (velocity of matched series, reused from production scoring)
                        │
                        ▼
family_evidence() → timing() → classify() → scores_for() → lifecycle()
                        │
                        ▼
marts: trend_scope (one row per topic), trend_scope_platforms (per topic x platform family),
       trend_scope_daily (lifecycle series), trend_scope_history (labels per run, for transitions)
```

Reused rather than rebuilt: `scoring.normalize_term` / `match_key` (spelling, aliases), `scoring.family` (YouTube
posts and views are one family, Bluesky and its trending list are one), the velocity definition (log2 of recent vs
baseline means with the same +1), `quality.zipf` (everyday-word test), `features.tokenize` and stopwords, the
leaderboard's own sources for board terms, and `trend_scores` velocity for matched level series.

## Topic model

| Concept | Example | How |
|---|---|---|
| Title format | `steal a ...`, `... rp`, `+1 ...`, `N nights ...`, `... but ...`, `... simulator` | `parse_title`: a leading verb + article from `format_verbs`, a count prefix, `+1`, `but`, or a suffix from `format_suffixes` |
| Subject | `brainrot` in "Steal a Brainrot", `squid game` in "Squid Game X" | the title minus its format |
| Topic | `brainrot`, `huss`, `attack on titan`, `egg` | 1-4 word title phrases that start on a content word; kept when 2+ independent adopters use them, they name an encyclopedia/media entry or a leaderboard term, or they're a big game's subject. A phrase used by exactly the same games as a longer one is dropped |
| Game | `grow a garden`, `99 nights in the forest` | every game with `game_min_players`+ live players |
| Leaderboard term | `freeze dried candy` | today's board, so the main page can show a scope label |

Generic words never become topics on their own: `genre_words` (simulator, obby, anime, ragdoll, horror, voxel, ...)
can't start or end a phrase, and `format_verbs` can't be a one-word topic.

**Copycats** (`adopters`): games by the same creator are one adopter. Creator ids are collected from Dec 21 2026
(`ingest/roblox.py`); until then, near-identical titles (difflib ratio >= `copycat_similarity`, or one title being
the other plus more words: "Steal a Brainrot" / "Steal a Brainrot but you can fly") are one adopter.
`top_adopter_share` is the largest adopter's share of the topic's games.

## Independent external evidence

Per platform family (`family_evidence`):

* **Posts** (Bluesky, YouTube, Hacker News, Reddit): distinct accounts, with copy-pasted texts counted once
  (`min(accounts, distinct texts)`). Posts in a **Roblox context** are counted apart (`roblox_context`): a marker
  word (`roblox_markers`: roblox, robux, #robloxshorts, ...) or a tracked game's title. For a game topic, its own
  title doesn't count as context. Roblox-context posts show Roblox culture travelling (YouTube Roblox creators),
  not independent interest. A family counts with `min_independent_authors`+ independent accounts.
* **Levels** (Wikipedia, GDELT, Google Trends, charts, Steam, Twitch, Mastodon tags): a series whose normalized
  name is the topic, or contains it as whole words (multi-word topics, and rare single words outside the
  Wikipedia top-1000 list, which is full of surnames). Wikipedia, GDELT and media charts are **knowledge**
  families: an established name outside any one social platform.
* **Everyday names** (`is_ambiguous`): a single word with Zipf >= `single_word_max_zipf` (2.5), or a phrase whose
  every content word has Zipf >= `phrase_common_zipf` (3.5), can't be confirmed by posts at all ("egg", "dress to
  impress", "murder mystery"). A multi-word name that an encyclopedia or media list carries is a name, not everyday
  words ("attack on titan" on AniList).
* **Same meaning**: if under `meaning_min_overlap` (15%) of a post family's posts use any of the top
  `meaning_top_terms` co-words of another platform or of the Roblox side (titles, descriptions, Roblox-context
  posts), it's another meaning and doesn't count. "Jujutsu" on Hacker News (the git-compatible VCS) has 0%
  overlap with "Jujutsu" on YouTube and in Roblox (the anime).

## Classification (`classify`)

`n_ext` = independent external families that count; `n_ind` = independent Roblox adopters.

| Rule (in order) | Scope |
|---|---|
| kind is a format | `roblox_native` with 2+ adopters (`native_min_independent`), else `emerging_unconfirmed` (one game is a title, not a wave). External posts are never considered: "steal a car" in the news says nothing about the format |
| `n_ext >= cross_min_families` (2), or `n_ext >= 1` with a knowledge family, Roblox games, and the topic isn't a game | with Roblox games: `broader_trend_adopted_by_roblox`, or `cross_platform` + spread `spreading_beyond_roblox` when the topic is a Roblox game itself or Roblox was clearly first (below); without Roblox games: `cross_platform` |
| `n_ext == 1` | `emerging_unconfirmed` |
| Roblox games only, 2+ adopters or `native_min_players`+ players | `roblox_native` (spread `roblox_content_outside` when Roblox-context posts exist elsewhere) |
| one small Roblox game cluster | `emerging_unconfirmed` |
| nothing | `uncertain` |

Classification is redone every run, so a topic moves between labels as evidence arrives; `trend_scope_history`
keeps each run's label and the dashboard's *Changes* tab lists topics whose label changed.

**Confidence**: `low` for emerging/uncertain and for everyday names outside `roblox_native`; `high` for
cross-platform labels with 3+ families (or 2 including a knowledge family) and for `roblox_native` with 3+ adopters on
a format or specific name (absence elsewhere is only as good as our coverage); otherwise `medium`. Under 3 days of
Roblox history caps it at `medium`. Notes say when creators are unknown.

**Lifecycle**: `insufficient_history` with < 3 Roblox days and < 7 days of external history; `emerging` when the
fastest counted series grew >= +25% (velocity 0.32) or most of the games are new / the first outside mention is a
few days old; `declining` at <= -25%; else `established`.

## Timing (`timing`)

`first_external_seen` is the first independent mention or level row among the counting families;
`earliest_game_created` comes from the games API. The order is only stated when our data can tell:

* `external_first`: the first Roblox game was created after the first outside mention, and every counting family
  was already collecting when the game was created.
* `roblox_first`: the game was created `order_min_days` (7)+ before the first outside mention, every counting
  family had been collecting 14+ days before the game, and no encyclopedia/media list names the topic.
* otherwise `unknown`, with the reason in `timing_note` (usually: the game predates our history).

`roblox_lag_days` = game created - first outside mention. None of this is evidence of origin or causation; the
dashboard says so wherever it shows timing.

## Scores (0-100, components stored next to each)

Each component is clipped to 0-1.

**Roblox momentum** (0 without Roblox games): `100 x (0.35 growth + 0.30 breadth + 0.15 novelty + 0.20 scale)`
* growth = log2((players now + 1) / (players at the window start + 1)) / 2  (4x = 1)
* breadth = log2(1 + independent adopters) / log2(11)  (10 adopters = 1)
* novelty = share of the topic's games created within `new_game_days`
* scale = log10(1 + players) / 6  (1M = 1)

**Cultural momentum** (0 without independent external evidence; Roblox never counts, so many Roblox game titles
can't raise it): `100 x (0.40 breadth + 0.30 growth + 0.20 volume + 0.10 knowledge)`
* breadth = counting families / 3
* growth = max velocity of the counting families / 2 (matched level series use `trend_scores` velocity)
* volume = log10(1 + independent accounts) / 3  (1,000 = 1)
* knowledge = 1 if a knowledge family counts

**Roblox adoption** (0 unless both sides exist): `100 x presence x (0.50 breadth + 0.30 growth + 0.20 recency)`
* presence = 1 with a knowledge family, else counting families / 2
* breadth, growth = the Roblox momentum components
* recency = 1 if the first game came after the first outside mention, else the novelty share

## Dashboard

*Roblox & scope* page (`app/scope_page.py`): counts per label; *Cross-platform* leaderboard (by cultural momentum),
*Roblox-native* leaderboard (formats / topics / games, by Roblox momentum, everyday-word themes hidden by default),
*Roblox adoption* (by adoption score, with timing), *Changes*; and a topic inspector with the label, confidence,
reasons, timing, score components, a platform breakdown (independent vs Roblox-context) and a lifecycle chart. The
Trends page shows a scope line in each leaderboard term's detail panel.

## Evaluation

`experiments/runs/trend_scope_2026_12/` (`evaluate.py`, `report.md`): Dec 20 run (as of Dec 19) and Dec 20, with
and without the safeguards. Regression tests: `tests/test_scope.py` (synthetic fixtures for each case).

## Known limitations

* **Short Roblox history**: snapshots start Dec 16 2026, so Roblox growth is over 3-5 days and most games predate
  every external source, so the adoption order is usually `unknown`.
* **Creators unknown until Dec 21 2026**: copycats are grouped by title similarity until creator ids accumulate;
  descriptions are collected but only used as context words so far.
* **Coverage bias**: YouTube searches include "roblox meme" / "roblox funny" and Bluesky searches include
  "brainrot", so those platforms over-sample Roblox and brainrot content; the Roblox-context split handles the
  first, not the second. Reddit isn't collected.
* **Name matching**: topics come from titles, so a game named after a show only links to it when a title phrase
  matches ("Squid Game X" -> "squid game" needs that show in a list or posts). Everyday-word topics can't be
  confirmed by posts by design, which can hide a real everyday-word trend (false negatives over false positives).
* **Same-meaning check** is word overlap, not semantics; tiny post sets aren't checked.
* No hand labels for scope yet, so no accuracy figure is claimed.
