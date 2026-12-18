---
name: trend-investigator
description: Explain why a Trendscope term is trending - what it is (product, meme, food, game, media, phrase), whether the rise is genuine, new or a resurgence, demand or buzz, and related trends - with cited evidence. Use for "what is X / why is X on the board / is X real".
---

# Trend investigation

Never invent an explanation. Every claim needs a source: our data (command output) or a web page you
opened (URL). Correlation in timing is not a cause: write "coincides with", not "because of", unless a
source says so.

## Procedure
1. **Our data first:** `python -m trendscope.evidence "<term>"`. Note sources, first day, peak, spike share,
   resurgence (`max_before_baseline`), authors and copy-paste share, example posts, board days, label.
2. **Read the example posts** in the dossier: they usually say what the term is (a product, a quote, a meme
   format). Chain posts ("if you see this...") are internet buzz, not product demand.
3. **Outside evidence** (web search) only for what our data can't say: what the thing is, when and where it
   started, a launch/news/event date. Prefer primary sources (brand, platform, official chart) and
   reputable press; note the publish date. Two independent sources for any causal claim.
4. **Classify:**
   - type: product · food · game · media/entertainment · meme/format · phrase · news/event · noise
   - status: new (first non-zero within the window, no earlier peak) · resurgence (earlier peak in our data or
     sources) · seasonal (same period last year, if a source shows it) · one-day spike
   - evidence: demand (search, reading, playing, charts) vs buzz (posts, chain posts), from the dossier's sources
   - related terms: other board terms sharing posts or topic (`leaderboard.topic`), spelling variants
5. **Verdict for the review log** (suggest only; the owner edits the CSV): real / noise / too_late, with why.

## Output (per term, ≤ 12 lines)
What it is · why it's rising (evidence, URLs) · new/resurgence/spike · demand vs buzz · related terms ·
suggested verdict · confidence (high/medium/low) and what would change it.
