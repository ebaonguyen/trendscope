-- Every run refetches the last 90 days and GDELT keeps adding late articles,
-- so keep the newest fetch of each term-day.
select
    cast(date as date)   as signal_date,
    source,
    category,
    lower(term)          as term,
    value,
    total
from {{ source('raw', 'gdelt_news') }}
qualify row_number() over (partition by lower(term), category, cast(date as date) order by fetched_at desc) = 1
