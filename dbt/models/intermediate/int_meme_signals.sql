-- Meme sources as daily signals for the memes_formats category, same shape as every other source:
--   imgflip    Imgflip's top ~100 templates by captions in the last 30 days, rank flipped
--              so climbing (or entering) the chart = a rising value
--   mastodon   distinct accounts using a trending hashtag that day (docs = accounts, so it
--              gets the same support threshold and common-word filter as text sources)
select signal_date, 'imgflip' as source, 'memes_formats' as category, lower(template) as term,
       max(101 - rank)::double as value, null::bigint as docs
from {{ ref('stg_imgflip_templates') }}
group by all

union all

select signal_date, 'mastodon', 'memes_formats', tag, max(accounts)::double, max(accounts)::bigint
from {{ ref('stg_mastodon_tags') }}
-- zeros are kept: each fetch reports the tag's last 7 days, so a 0 is a known quiet day, not a missing one
group by all
