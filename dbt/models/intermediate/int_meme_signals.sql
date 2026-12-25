-- Meme sources as daily signals for the memes_formats category, same shape as every other source:
--   imgflip    Imgflip's top ~100 templates by captions in the last 30 days, rank flipped
--              so climbing (or entering) the chart = a rising value
select signal_date, 'imgflip' as source, 'memes_formats' as category, lower(template) as term,
       max(101 - rank)::double as value, null::bigint as docs
from {{ ref('stg_imgflip_templates') }}
group by all
