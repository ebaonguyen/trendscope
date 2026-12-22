# Validation: copied_posts against the original model

`report.md` counts every fragment of a pasted text as its own term, because the experiment runner skips the
`merge_fragments` step of the daily run. These checks look at what a dashboard reader would have seen.

## Board after merging fragments, Nov 24 - Dec 20 (`live_board.py`)

| | original | copied posts rejected |
|---|---:|---:|
| board rows | 158 | 148 |
| labelled real terms shown | 26 | 26 |
| labelled noise terms shown | 9 | 4 |
| precision on labels | 0.743 (n=35) | 0.867 (n=30) |
| top-3 precision | 0.787 | 0.935 |
| days with noise at #1 | 6 | 2 |
| rank AUC (95% interval) | 0.41 (0.16-0.67) | 0.48 (0.21-0.77) |

## Regressions looked for

- **Real trends lost:** none of the labelled ones, at any threshold from 0.3 to 0.6. Hacker News terms as low as 0.54
  (one article resubmitted) are the closest; the source is left out so a wave of resubmissions isn't rejected.
- **Categories:** every category except memes_internet is unchanged. All of memes_internet's flags in this range came
  from copied posts, so the category is now empty.
- **Earliness:** unchanged (median 0 days from first flag to peak).
- **Ranking:** the rank AUC gain is inside its interval. Fewer false positives is supported; better ordering of
  what remains is not.
- **Frozen Dec 20 baseline:** same 5 terms as before this change. Its signals predate the `texts` column, so the
  check never fires there; no copied-post term was on that board.

## Unseen source: YouTube

YouTube had 9 of the 10 days it needs on Dec 21, so nothing was tuned on it. Scoring Dec 20 with the minimum history
lowered to 8 days and the minimum baseline to 5 (a simulation): YouTube puts 37 terms on the board before merging
and 13 are rejected as copies ("gadgets2024 transform", "items available", "auto vice": pasted tag blocks). After
merging, 8 rows become 5. YouTube terms have no labels, so this is a reading of the terms, not a precision figure.
Twelve of the 24 left are one film trailer (Golmaal 5), cut to 2 rows by merging.

## Limits

- The 10 dropped noise terms come from 3 copy-paste waves (drop a random meme, how Pinterest sees me, drop a
  plushie). The labels are in-sample: the audit had already shown these terms.
- A viral format that spreads by copying is rejected too. It stays in `rejected_terms` with its reason.
- `texts` is counted per day and summed, so one text pasted on three days counts three times.
- Four labelled-noise terms remain: ssh, remake, cranberry, wholesome snack.
