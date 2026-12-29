# Framework evaluation: six real decisions

Dec 28 2026, commit `fefb13f`. Each decision was worked through with the seven skills, using the repo's data. Nothing
here was implemented. Numbers come from `experiments/runs/framework_eval_2026_12/evaluate.py` (Nov 24 - Dec 27
replay, 176 flags, 63 terms) unless a line names another source.

**Read this as a first pass, not a blind test.** One agent gathered the evidence, wrote the skills and then applied them,
so what it found also shaped them. It shows whether the skills lead somewhere useful, not whether a fresh session would
reach the same answers.

| # | Decision | Result | Approval needed |
|---|---|---|---|
| 1 | Generic Hacker News words | No new rule. The original problem is mostly fixed; label what's left | no |
| 2 | Extreme z-scores from tiny baselines | Wikipedia is fixed. The same cause is still in YouTube growth, but fixing it changes no board | no |
| 3 | Roblox-native vs broader trends | Keep the labels, don't filter the board with them. Label about 50 topics | no |
| 4 | Add TikTok as a source | Reject: no access this project qualifies for | no |
| 5 | A new scoring algorithm | Not yet: it couldn't be judged with today's labels | no |
| 6 | GDELT and the lost day (found in the audit) | Fix first: cap GDELT's time | **yes** |

## 1. Generic Hacker News words on the board

**Skills:** fix-root-causes, project-goals, prove-it-works.

**Evidence**
- Measured: of 12 Hacker News terms labelled noise, 2 still reach a replayed board: "ssh" and "meta". The other
  10 don't.
- Measured: neither is an everyday word used generically. On Dec 24-26, 7 of 21 "meta" posts are one story (the Dutch
  ban on its smart glasses) and the others are unrelated news about the company.
- Measured: "ruby", unlabelled and on the Dec 26 board, is a real event: 4 of 13 posts are the Ruby 4.1 release.
- Measured: 9 of the 30 Hacker News terms in the replay have no verdict.

**Decision:** add no rule. The remaining cause is different: a well-known name mentioned for many unrelated reasons.
Two known cases don't justify a rule (fix-root-causes, step 5). The Gemini check already removes "meta".
Next step: label the 9 terms.

**Where the skills fell short:** principle 2 says "name a specific thing", and "meta" is a specific thing. It doesn't say
whether a famous name with no single story counts. See question 2 below.

## 2. Extreme z-scores from tiny baselines

**Skills:** fix-root-causes, project-goals, prove-it-works.

**Evidence**
- Measured: the reported Wikipedia problem is gone. The highest breakout z in the committed Dec 26 list is 28
  (it was 178,163); on the board it is 11.
- Measured: the cause, a ratio against a baseline of zero, is still in post sources. Growth is
  `log2((now + 1) / (before + 1))` on mentions per 1,000 accounts. On YouTube one account was worth 28 on Dec 22, so
  the "+1" is 1/28 of an account and a new term gets close to maximum growth. "zelda" went from 0 to 12 accounts: growth 6.8,
  first place that day.
- Measured: 12 of 23 YouTube flags had a zero baseline, against 11 of 87 on Hacker News.
- Measured: counting "+1 account" instead gives "zelda" 2.3 and lowers its score from 57.6 to 40.4. Across 34 days it
  adds and drops **no** term. Only the order changes.

**Decision:** don't change production. The mechanism is real, but the fix moves order only, and order can't be judged
with 2 noise terms (decision 5). Keep the variant for when it can. It is known weakness 4 in
`docs/scoring-methodology.md`, now with a measured effect.

**Where the skills fell short:** step 5 of fix-root-causes (look for the pattern elsewhere) is what turned a solved problem
into a finding. But nothing says what to do when a cause is real and its fix changes nothing visible. I used the noise bar
in project-goals, which is written for comparing versions.

## 3. Roblox-native trends vs broader culture

**Skills:** design-principles, project-goals, empirical-research.

**Evidence**
- Measured: the classifier exists. On Dec 26 it labels 360 topics: 319 Roblox-native, 29 unconfirmed, 6 adopted by
  Roblox, 6 cross-platform.
- Measured: no topic has a hand label, so its accuracy is unknown.
- Measured: "socials", a word from pasted video descriptions, is one of the 6 cross-platform topics, at medium
  confidence. The input was fixed on Dec 28, after that run.
- Measured: which came first, Roblox or the outside world, is unknown for 356 of the 360.

**Decision:** keep showing the labels beside the board and don't use them to filter it. Principle 7 says to show
platform trends as what they are, and an unmeasured classifier shouldn't remove rows. Label about 50 topics, taking
all 12 adopted and cross-platform ones first, since those are the claims a reader would act on.

**Where the skills fell short:** principle 7 says to show platform-native trends, but not where. Whether they belong on the
main board or only on their own page is still open.

## 4. Add TikTok as a source

**Skills:** empirical-research, subtract-before-you-add, project-goals, design-principles.

**Evidence**
- Measured: the gap is real. Memes have 1 real label out of 25, and only one term in 34 days was confirmed by
  two independent sources.
- External: TikTok's [Research API](https://developers.tiktok.com/products/research-api/) asks for affiliation with an
  eligible academic or non-profit body, a research proposal and an ethics review. (Read from a copy stored in October
  2026.)
- Measured: `tiktok.com/robots.txt` allows `/tag` and `/discover` for general crawlers and disallows several named
  AI crawlers. A scraper would depend on that and on page markup.
- Assumed: Creative Center's trending list has no free official API. Its site is blocked from this environment, and
  searches returned only third-party scrapers.
- Measured, from subtract-before-you-add: two collectors are already built and have never landed a row, Twitch and
  Reddit. Twitch needs only a free key. Reddit needs its approval.

**Decision:** reject TikTok. There is no access this project qualifies for, and a scraper would break often (principles 6
and 8). If more confirmation is wanted, turn on Twitch first: no new code, though it helps games, not memes.
YouTube Shorts is the nearest thing to TikTok already here and has been scored only since Dec 22.

**Where the skills fell short:** empirical-research starts with the problem and leaves access for later, so most of the work
came before the blocker. I added a line: for a source, check access and terms first.

## 5. Is a new scoring algorithm justified?

**Skills:** empirical-research, project-goals, design-principles, prove-it-works.

**Evidence**
- Measured: the last candidate, `rarity_50_counts`, looked better on known labels (ranking 0.50 to 0.57) and then failed
  its blind test. Source: `experiments/runs/ranking_2026_12/notes.md` and commit `56d5f21`. I didn't rerun it.
- Measured: only 2 labelled-noise terms still reach the boards. On Nov 24 - Dec 20 there is one, and the ranking score
  is 0.50 with an interval of 0.29-0.71.
- Measured: hold rate is 0.32, with a 95% interval of 0.21-0.42 over 39 terms. A new algorithm would need a very large
  effect to show.
- Measured: the weakest result is timing. Real terms are first flagged a median of 0 days before their peak, and
  5 of 28 before it.

**Decision:** not yet. A better formula and a worse one would look the same. Collect labels first. When scoring is
revisited, aim at earliness, the project's purpose, instead of at order.

**Where the skills fell short:** they worked. The noise bar in project-goals answered this in one step. It doesn't say
how many new labels are enough, and I don't have a tested number.

## 6. GDELT and the lost day

Not on the original list. The audit found it and it matters more than the other five.

**Skills:** fix-root-causes, subtract-before-you-add, project-goals, design-principles.

**Evidence** (Actions logs for the six runs Dec 22-27)
- Measured: the Dec 23 run was cancelled at its 45-minute limit. The commit step was skipped, so every source lost that
  day. YouTube, Steam, Roblox and charts can't be collected again.
- Measured: GDELT took 35, 39 and 36 minutes on Dec 24, 25 and 26. It is still retrying in the last lines of the Dec 23
  log. The other collectors I could time finish within about 3 minutes.
- Measured: GDELT answered "too many requests" 40-57 times per run. Each failing term waits 25, then 50 seconds.
- Measured: for that time it lands 10-15 of its 27 terms. `health` says ok, because it compares GDELT with its own past.
- Measured: completed runs took 38-45 minutes. The Dec 27 run finished with about 30 seconds left.
- Measured: GDELT put 4 terms on the replayed boards (stanley cup, pilates, pickleball, matcha), 15 flags, none backed
  by a second source.

**Cause:** collectors are isolated against errors but not against time. A slow source can use the whole run's limit,
and saving happens only at the end.

**Decision, for Eric's approval:** give GDELT a time budget of about 5 minutes and stop early after repeated refusals,
keeping what it has. Then decide from two weeks of data whether it earns its place. Raising the limit alone would
hide the cause. Saving raw data before the slow steps is a good second step.

**Where the skills fell short:** no skill would have found this. All seven start from a question someone asks, and the health
check said everything was fine. It came from reading the run logs during the audit. Principle 8 covers it because the audit
came first.

## Refinements

Made: empirical-research now checks a source's access and terms first (decision 4), with the full checklist in its
`references/new-source.md`.

Proposed, not made:
1. In fix-root-causes, say what to do when a real cause has no visible effect: record it as a known weakness and move on.
2. Have a fresh session run two of these decisions with and without the skills, as was done for the first five skills.
3. After the next ten logs, drop any template section that is usually "none".
4. Add a check to `health` for items landed out of items asked for.

## Unresolved questions

1. **GDELT:** approve the time budget in decision 6?
2. **What is a trend here?** Does a famous name with no single story ("meta") belong on the board? And a one-day event
   ("ruby")? Six real terms were flagged on one-day spikes, so a rule against spikes would cost real trends.
3. **How early is early enough?** The goals suggest a median of at least one day before the peak. Is that worth more
   uncertain rows?
4. **Labels:** precision, ranking and scope all wait on them. Is a short weekly labelling session realistic?
5. **Precision:** should `too_late` count against it? The backtest counts it as not real, which gives 0.78. Leaving it out
   gives 0.93.
6. **Does the board change what you do?** Nothing records it, so dashboard usefulness can't be measured.
7. **PR 27** has the fix for the crashing `datacheck`. Merge it, or take that fix on its own?
