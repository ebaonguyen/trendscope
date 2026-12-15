-- One tidy daily signal table for the ML step: text share (Reddit, HN, Bluesky)
-- plus Wikipedia pageviews and Google Trends interest, one row per date/source/category/term.
select signal_date, source, category, term, value, docs
from {{ ref('int_term_daily') }}

union all

select signal_date, source, category, term, value, null as docs
from {{ ref('stg_wiki_pageviews') }}

union all

select signal_date, source, category, term, value, null as docs
from {{ ref('stg_gtrends') }}
