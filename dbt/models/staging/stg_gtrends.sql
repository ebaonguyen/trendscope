-- Google Trends rescales 0-100 on every request, so mixing snapshots would be wrong.
-- Keep only the newest fetch for each term.
select
    cast(date as date)   as signal_date,
    source,
    category,
    lower(term)          as term,
    value
from {{ source('raw', 'gtrends') }}
qualify fetched_at = max(fetched_at) over (partition by lower(term))
