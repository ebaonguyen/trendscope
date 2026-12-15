select
    cast(date as date)   as signal_date,
    source,
    category,
    lower(term)          as term,
    max(value)           as value
from {{ source('raw', 'wiki_pageviews') }}
group by all
