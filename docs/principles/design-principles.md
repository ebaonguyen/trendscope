# Design principles

What TrendScope optimizes for when two good things conflict. Each principle comes from something that happened
in this project. The `design-principles` skill applies them; targets and measurements are in
[project-goals.md](../goals/project-goals.md).

**Purpose:** show one reader the specific products, memes, foods, games and media that are starting to rise,
early enough to matter, using only free sources.

## The principles

### 1. Find it before the peak
Prefer signals and rules that fire while a rise is under way. Avoid gates that can only pass once a trend is
already obvious, and don't call something early without measuring days to peak.
*Why:* the median labelled-real term is first flagged on the day its series peaks (0 days, n=28). This is the
project's stated purpose and its weakest measured result.

### 2. Name a specific thing
A board row must tell the reader what is rising: "zelda movie", not "archive". Prefer names, phrases and stories
over single everyday words. Avoid explaining a vague term with more labels; reject it.
*Why:* everyday words were most of the hand-labelled noise (`experiments/runs/tags_and_words_2026_12/notes.md`).

### 3. Count independent evidence once
Count people, not posts; source families, not feeds; texts, not copies. Avoid any "confirmed" label whose parts
share an audience or a text.
*Why:* 10 of 14 noise terms in one audit were copied posts, and YouTube posts and views are the same videos.

### 4. Unknown is not zero
A day not collected, an item below a list's cutoff and a term with no history are unknown. Model them as unknown
or give a bound. Avoid ratios against a baseline the source never measured.
*Why:* filling unlisted days with 0 gave Wikipedia z-scores up to 178,163; with a bound instead, the highest is 28
(Dec 26).

### 5. Fix the mechanism, not the word
Ask what lets this kind of term through, and fix that. The blocklist and phrase list are the last resort, for
terms no general rule can separate.
*Why:* the copied-post and tag-only rules each removed a class of noise. A blocklist line removes one word and
hides the problem from every past replay.

### 6. Everything on the pipeline earns its place
A source, rule, dependency or model stays while it changes a result someone uses. Weigh what it adds against run
time, failures and upkeep. More data and more flags are not benefits in themselves.
*Why:* Bluesky, Mastodon, Imgflip and the IsolationForest score were all removed. The last changed no board in 23
replayed days.

### 7. A platform is not the culture
Activity inside one platform (Roblox, YouTube, Hacker News) is evidence about that platform. Call a trend broad
only with independent evidence elsewhere, and show platform-native trends as what they are instead of hiding them.
*Why:* without this rule 66 Roblox-derived topics looked cross-platform on Dec 19; with it, 4.

### 8. One failure stays one failure
No source may cost another source its data. That covers time as well as exceptions: slow is a way of failing.
Protect snapshot data first (YouTube, Steam, Roblox, charts), because a missed day can't be collected again.
*Why:* on Dec 23 the daily run hit its time limit while GDELT was retrying, and every source lost that day.

### 9. Stay free, replayable and explainable
Every score can be rebuilt from committed data and every rejection carries a reason. No paid service, no server,
and nothing the board depends on that can't be switched off.
*Why:* replays are the only way this project can compare two versions of itself.

## When principles conflict

Apply in this order. The higher one wins unless Eric decides otherwise for that case.

1. **Data that can't be collected again, and honest measurement** (4, 8, 9). Never trade these for a better board.
2. **The reader can trust a row** (2, 3, 5, 7).
3. **Earliness** (1).
4. **Coverage**: more categories, sources or terms.
5. **Simplicity** (6) breaks ties: when two options differ by less than the noise in
   [project-goals.md](../goals/project-goals.md#what-a-difference-must-beat), take the one with less to maintain.

Common cases:

| Conflict | Resolution |
|---|---|
| Early but unconfirmed | Show it with low confidence and the reason. Don't wait for a second source, and don't call it confirmed |
| A filter removes noise but also a real trend | Eric decides, seeing the names on both sides. He has accepted this twice ("encryption"; the Gemini check losing 1 of 70) |
| A platform-only trend is large | Show it labelled as platform-native; size doesn't make it broad |
| A new source covers a gap but is fragile | It must be isolated in time and failure first (8), then judged on what it adds (6) |
| A rule scores better but can't be explained | Keep the explainable one unless the gain clears the noise bar |

## Changing this document

Eric owns the principles. Propose a change when a decision was hard to settle with them, when two of them gave
opposite answers this table doesn't cover, or when the evidence behind a *Why* line stops being true. Link the
decision that prompted it. Update a stale number in the same change that made it stale.
