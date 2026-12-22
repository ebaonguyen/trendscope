-- How fast the Shorts mentioning each term are gaining views, by upload day.
-- A term whose Shorts suddenly rack up views is trending even if few new Shorts use it.
select
    t.post_date                         as signal_date,
    'youtube_views'                     as source,
    t.category,
    t.term,
    count(distinct t.post_id)           as docs,
    count(distinct t.copy_id)           as texts,
    sum(g.views_per_day)                as views_per_day
from {{ ref('int_post_terms') }} t
join {{ ref('fct_youtube_view_growth') }} g on t.post_id = 'yt_' || g.video_id
where t.source = 'youtube' and g.views_per_day is not null
group by all
