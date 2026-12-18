-- Latest current-players snapshot per game per day. Names fall back to the last known name.
select
    cast(date as date)                                         as signal_date,
    appid,
    coalesce(name,
             last_value(name ignore nulls) over (partition by appid order by fetched_at
                                                 rows between unbounded preceding and unbounded following),
             'app ' || appid)                                  as game,
    players,
    lists,
    released
from {{ source('raw', 'steam_tracked') }}
qualify row_number() over (partition by appid, cast(date as date) order by fetched_at desc) = 1
