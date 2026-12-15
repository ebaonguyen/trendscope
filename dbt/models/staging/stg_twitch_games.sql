select
    cast(date as date)   as signal_date,
    game_id,
    name                 as game,
    viewers,
    live_channels,
    rank
from {{ source('raw', 'twitch_games') }}
qualify row_number() over (partition by game_id, cast(date as date) order by fetched_at desc) = 1
