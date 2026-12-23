-- One tidy daily signal table for the ML step, one row per date/source/category/term:
--   text share of posts (Reddit, HN, Bluesky, YouTube), YouTube view velocity (log-scaled),
--   game players/viewers/chart positions (Steam, Twitch, Roblox), meme templates (Imgflip),
--   trending hashtags (Mastodon), media/app/search charts, Wikipedia pageviews, Google Trends interest
--   and GDELT news article counts.
-- texts: distinct texts behind docs (post sources only), so copied posts can be told from independent ones
select signal_date, source, category, term, value, docs, texts
from {{ ref('int_term_daily') }}

union all

-- log scale so one viral Short doesn't drown out everything else
select signal_date, source, category, term, ln(1 + views_per_day) as value, docs, texts
from {{ ref('int_youtube_term_velocity') }}

union all

select signal_date, source, category, term, value, null as docs, null as texts
from {{ ref('stg_wiki_pageviews') }}

union all

select signal_date, source, category, term, value, null as docs, null as texts
from {{ ref('stg_gtrends') }}

union all

select signal_date, source, category, term, value, null as docs, null as texts
from {{ ref('stg_gdelt_news') }}

union all

select signal_date, source, category, term, value, null as docs, null as texts
from {{ ref('int_game_signals') }}

union all

select signal_date, source, category, term, value, docs, null as texts
from {{ ref('int_meme_signals') }}

union all

select signal_date, source, category, term, value, null as docs, null as texts
from {{ ref('int_chart_signals') }}
