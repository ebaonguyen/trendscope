# Gemini check on the hand labels, Dec 28 2026

First run of `python -m trendscope.ml.ai_check` (gemini-3.5-flash-lite), in the ai-check workflow. The bar was set before
it ran: at least 40% of noise rejected, at most 5% of real or too_late terms lost. Full answers: `report.md`.

| reject | noise rejected | real or too_late lost | pass |
|---|---:|---:|---|
| filler | 21 of 57 (37%) | 1 of 70 ("unbox", too_late; none of the 52 real) | **no**, misses the noise bar |
| filler + kind | 37 of 57 (65%) | 21 of 70 (30%) | no |

- **`filler` is safe but modest.** `kind` costs too much: vtuber, serum, encryption and amigurumi are kinds of things.
- **Little of it is new.** Under today's rules (Nov 24 to Dec 27 replay) two of the noise terms marked in the review log still
  reach the board, "meta" and "ssh". `filler` removes "meta" and also drops "unbox". Its value is in new junk words
  before anyone writes a rule for them.
- **It can't catch names that aren't trending.** ssh, warren buffett, laravel and tls are specific things.
- 13 labelled terms on the watchlists or in phrases.txt are never asked about; they count as kept.
- The prompt was written by someone who had seen the labels. None of the labelled terms is an example in it.

## Second run, same prompt and labels
The answers move between runs. `filler` rejected 25 of 57 noise and lost 3 of 70: "unbox" again, plus "crypto" and "gamedev",
both marked real. That passes the bar the first run missed, so one run can't settle it. Terms called filler both times: 20 of
57 noise (35%) and only "unbox" lost. If rejecting is turned on, ask twice and reject only when both answers agree.

## Turned on: asked twice, only matching answers count
Eric chose to turn it on (Dec 28). The final code, measured once: `filler` removes 22 of 57 noise (39%) and loses 1 of 70,
"mina" (real). "satellites" and "unbox" were saved by the two answers differing. It is still just under the 40% bar, which the
owner accepted. Which one or two trends it loses changes from run to run. Full answers: `report_asked_twice.md`.
