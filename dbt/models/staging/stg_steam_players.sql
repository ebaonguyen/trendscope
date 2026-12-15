-- Latest snapshot per game per day (manual re-runs can add more than one).
select
    cast(date as date)                  as signal_date,
    appid,
    coalesce(name, 'app ' || appid)     as game,
    players,
    peak_players,
    rank
from {{ source('raw', 'steam_players') }}
qualify row_number() over (partition by appid, cast(date as date) order by fetched_at desc) = 1
