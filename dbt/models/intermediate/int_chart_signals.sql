-- Media, app and search charts as daily signals. Charts with a real metric (TMDB popularity,
-- Trakt watchers, AniList trending, Google searches) use it; rank-only charts flip the rank
-- so climbing the chart = a rising value, like Steam's store charts.
select signal_date, source, category, lower(title) as term,
       max(coalesce(value, 101 - rank))::double as value
from {{ ref('stg_charts') }}
group by all
