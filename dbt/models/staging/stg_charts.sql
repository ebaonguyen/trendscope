-- Latest snapshot per chart entry per day (manual re-runs can add more than one).
select
    cast(date as date)   as signal_date,
    source,
    chart,
    category,
    rank,
    title,
    creator,
    value,
    url,
    image_url
from {{ source('raw', 'charts') }}
where title is not null and title <> ''
qualify row_number() over (partition by source, chart, lower(title), cast(date as date) order by fetched_at desc, rank) = 1
