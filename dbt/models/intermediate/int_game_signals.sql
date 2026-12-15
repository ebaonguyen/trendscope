-- Games as daily signals in the same shape as every other source (category = games):
--   steam_players   daily peak concurrent players
--   twitch_viewers  live viewers
--   steam_charts    store chart position, flipped so climbing the chart = a rising value
--   roblox_players  live players per Roblox experience (explore API charts)
select signal_date, 'steam_players' as source, 'games' as category, lower(game) as term,
       max(greatest(players, peak_players))::double as value
from {{ ref('stg_steam_players') }}
group by all

union all

select signal_date, 'twitch_viewers', 'games', lower(game), max(viewers)::double
from {{ ref('stg_twitch_games') }}
group by all

union all

select signal_date, 'steam_charts', 'games', lower(game), max(101 - rank)::double
from {{ ref('stg_steam_featured') }}
group by all

union all

select signal_date, 'roblox_players', 'games', lower(game), max(players)::double
from {{ ref('stg_roblox_games') }}
group by all
