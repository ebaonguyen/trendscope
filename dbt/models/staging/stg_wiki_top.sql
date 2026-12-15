select
    cast(date as date)                 as signal_date,
    replace(article, '_', ' ')         as term,
    max(views)                         as views,
    min(rank)                          as rank
from {{ source('raw', 'wiki_top') }}
group by all
