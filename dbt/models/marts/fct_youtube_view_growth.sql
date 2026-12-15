-- How fast each Short is gaining views: compare its first and latest daily snapshot.
-- A video picked up today has a single snapshot, so its growth is views per day since upload.
with snaps as (
    select
        s.*,
        first_value(views)       over w as first_views,
        first_value(fetched_at)  over w as first_fetched_at,
        row_number() over (partition by video_id order by fetched_at desc) as rn
    from {{ ref('stg_yt_video_stats') }} s
    window w as (partition by video_id order by fetched_at)
),

latest as (select * from snaps where rn = 1)

select
    l.video_id,
    p.title,
    p.category,
    p.channel,
    p.url,
    p.created_at                                        as published_at,
    l.views,
    l.likes,
    l.comments,
    case
        when l.fetched_at > l.first_fetched_at
            then (l.views - l.first_views)
                 / greatest(date_diff('hour', l.first_fetched_at, l.fetched_at) / 24.0, 1)
        else l.views / greatest(date_diff('hour', p.created_at, l.fetched_at) / 24.0, 1)
    end                                                 as views_per_day,
    l.likes / nullif(l.views, 0)                        as like_rate
from latest l
left join {{ ref('stg_posts') }} p on p.post_id = 'yt_' || l.video_id
