-- Latest snapshot per experience per day.
select
    cast(date as date)                          as signal_date,
    universe_id,
    coalesce(name, 'universe ' || universe_id)  as game,
    players,
    chart,
    rank
from {{ source('raw', 'roblox_games') }}
qualify row_number() over (partition by universe_id, cast(date as date) order by fetched_at desc) = 1
