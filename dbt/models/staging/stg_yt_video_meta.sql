-- Latest title, tags, hashtags and cleaned description per Short (creators edit tags after upload).
select
    video_id,
    fetched_at,
    published_at,
    cast(published_at as date) as published_date,
    category,
    channel,
    coalesce(title, '')       as title,
    coalesce(tags, [])        as tags,
    coalesce(hashtags, [])    as hashtags,
    coalesce(description, '') as description,
    language
from {{ source('raw', 'yt_video_meta') }}
where video_id is not null
qualify row_number() over (partition by video_id order by fetched_at desc) = 1
