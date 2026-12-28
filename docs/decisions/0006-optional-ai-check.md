# 0006. One optional AI check, on Gemini's free tier

- **Date:** 2026-12-28
- **Status:** proposed (accepted when the owner merges it)
- **Revisit:** yes, after its first measurement on the hand labels

## Context and problem
Most noise on the board is ordinary words. Word frequency, capitalization and title rules remove some, but can't tell
"vtuber" from "archive". The owner asked for an automatic, free alternative to labelling them by hand.

## Options considered
1. Keep adding word lists and rules.
2. A language model on a free tier, asked once a day about the few terms that reach the board.
3. A local model in the GitHub Action: no key, but slow to download and weak at names from this month.

## Decision
Option 2, Gemini's free tier. It is optional: without `GEMINI_API_KEY`, or on any error, the board is unchanged.

## Reasoning
A board is under 50 terms, so it takes about one request a day. The free tier has no billing account, so it can't cost
money. The model only sorts terms into fixed kinds; code decides what happens to them.

## Consequences
- It starts with `reject: []` (answers recorded, nothing removed). The bar for rejecting terms, set before the first run:
  at least 40% of noise rejected and at most 5% of real or too_late terms lost (`python -m trendscope.ml.ai_check`).
  Two runs disagree: rejecting `filler` removes 37% then 44%, and loses 1 then 3 of 70, so a single answer is not reliable. Turning it on anyway is the owner's
  call. See `experiments/runs/ai_check_2026_12/notes.md`.
- Model names get retired. When one does, requests fail, a warning is logged and the board goes back to no AI check.
- Terms and public post titles go to Google, which may use free-tier data to improve its products. Never send anything else.
- Backtests don't include it: replaying it would need a request per past day.
