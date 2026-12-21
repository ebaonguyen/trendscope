-- Latest snapshot per experience per day. visits/favorites/created come from the games API (null on older rows);
-- creator_*, genre and description since Dec 21 2026 (null before).
select
    cast(date as date)                          as signal_date,
    universe_id,
    coalesce(name, 'universe ' || universe_id)  as game,
    players,
    chart,
    rank,
    visits,
    favorites,
    created,
    creator_id,
    creator_name,
    creator_type,
    genre,
    description
from {{ source('raw', 'roblox_games') }}
qualify row_number() over (partition by universe_id, cast(date as date) order by fetched_at desc) = 1
