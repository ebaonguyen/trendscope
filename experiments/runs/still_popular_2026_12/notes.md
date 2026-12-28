# Still-popular meme formats, Dec 28 2026

Asked by Eric: "funny video finger is noise, but something like 'in this town' is a real trend but isn't being picked
up". Output of the replay: `replay.txt`.

## Why "in this town" was missed
1. **Split counts.** Its Shorts were counted as "in this town" and "inthistown", in memes_formats and memes_internet.
   No single series reached 12 channels in 3 days on most days; joined they reach 12 to 17 on Dec 24 to 26.
2. **It looks flat.** The original went up on Nov 13 and Google interest peaked Dec 1, but YouTube collection starts
   Dec 13. The growth test compares it with days when it was already big (velocity between -0.8 and +0.6).
3. TikTok, where it began, isn't a source.

## Why "funnyvideo finger" got on
Channels paste one tag block under unrelated game videos. No title says it. `detection.tag_only_terms` rejects it on
the leaderboard; `youtube_terms.min_titles` now does the same for the Shorts tab.

## Result
"in this town" is found on 9 of the 10 days, "boom clap" (a magic-trick format, 85 channels) on all 10, "papa frita" on
3 and "huss huss" on 1 (both spin-offs of "in this town"). Nothing else gets through at the configured bars.

## Read with care
- **In-sample.** The bars were set on these days, around one trend known to be real. None of the four terms has a hand
  label. The new days from Dec 28 are the first real test.
- **View rank is the fragile bar.** "in this town" sits at 0.47 to 0.58; at 0.55 it's found on 1 day, and with no bar
  "tung tung sahur" (old, few views) comes in every day.
- **Hashtags and dates are as collected**, but view counts are each Short's latest, so past days see slightly more
  views than they would have.
- "boom clap" titles are near copies of each other. It's kept because 85 channels and a median of 570,000 views are a
  format, not spam under unrelated videos.
- The backtest and experiment replays don't include these rows.

## Age and rank (added after Eric's reply)
Eric: "a month is long enough to still be considered a trend especially when things like labubu are being picked up".
There was never an age limit, but the first version scored these rows under 10, so they always listed last. They now
score 40 x channels / (channels + 30), which is 10 at the 10-channel minimum. On Dec 26 "in this town" scores 20.6;
labubu, marked real, scored 14 to 32 on the four days it was flagged. The curve is a judgement call, not tested on labels.
