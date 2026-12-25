# Top lists and one row per story (Dec 23, 2026)

Two changes, each measured on its own with `validate.py`. Neither could be tested on the labelled Nov 24 - Dec 20 range:
no top-list source was scored before Dec 21 and YouTube wasn't scored at all. None of the terms below has a label.

## 1. Absent from a top list is unknown, not 0

**Cause.** Mastodon reports about 40 trending hashtags, each with 7 days of history. A tag's other days have no row and
were read as 0, so any newcomer rose from nothing. The Dec 22 run, Mastodon's first, put 12 hashtags in the
top 12 of 18 rows, with weekly ones (#silentsunday, #monsterdon, #monochromemonday) among them.

| Dec 22 run replayed | rows | Mastodon rows |
|---|---:|---:|
| absent = 0 (matches the live board term for term) | 18 | 12 |
| absent = unknown, 14 observed baseline days | 7 | 0 |

The same flaw applied to 10+ lists still warming up. With the minimum history lowered so that all of them were scored on
Dec 21, 28 of 61 board rows were Google "Trending now" searches; 93% of the terms on that list appear on one day only.

**Cost.** Lists can't put a newcomer on the board, including real news (#frankievalli). The earliest any list series
qualifies is about Jan 1. The games and media "movers" tables follow the same rule and fill in then.

## 2. One row per story

A term joins a story when it shares 60% of the smaller term's posts and 40% of its own with any term already in it.

| Dec 21 with YouTube scored early (simulation) | rows |
|---|---:|
| fragments only (before) | 21 |
| 0.5 / 0.3 | 10 |
| **0.6 / 0.4 (shipped)** | 12 |
| 0.7 / 0.5 | 14 |

Six rows for one film trailer (Golmaal) become one. At 0.5/0.3 unrelated game videos start chaining into one row.

**Labelled range (Nov 24 - Dec 20):** 155 -> 154 rows. The one merge is "satellites" into "spacex", both labelled real
and about the same story; it stays listed as a variant.

## Limits

- The story thresholds were chosen on these boards, and YouTube is a simulation (8 days of history, 5 of baseline).
- With YouTube scored for Dec 20 the same way, one row chains 11 game-video terms (Franklin GTA, Roblox, Sonic) that
  share tag blocks rather than a story.
- Once lists have 14 days, steady ones (Steam, Roblox, anime) may still crowd the board: their scores use raw player
  counts, which aren't comparable with post shares.
