select
    video_id,
    fetched_at,
    cast(fetched_at as date) as snapshot_date,
    views,
    likes,
    comments
from {{ source('raw', 'yt_video_stats') }}
where video_id is not null
qualify row_number() over (partition by video_id, cast(fetched_at as date) order by fetched_at desc) = 1
