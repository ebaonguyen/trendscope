select
    cast(date as date)   as signal_date,
    chart,
    appid,
    name                 as game,
    min(rank)            as rank
from {{ source('raw', 'steam_featured') }}
where name is not null and name <> ''
group by all
