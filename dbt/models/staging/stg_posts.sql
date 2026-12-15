-- All discovery posts in one shape. Posts are re-collected across runs, so keep the
-- latest copy of each (highest score = most recent snapshot of the same post).
with unioned as (
    select * from {{ source('raw', 'reddit_posts') }}
    union all by name
    select * from {{ source('raw', 'hn_posts') }}
    union all by name
    select * from {{ source('raw', 'bsky_posts') }}
    union all by name
    select * from {{ source('raw', 'youtube_posts') }}
)

select
    id                                   as post_id,
    source,
    category,
    channel,
    created_at,
    cast(created_at as date)             as post_date,
    coalesce(title, '')                  as title,
    coalesce(title, '') || ' ' || left(coalesce(body, ''), 200) as text,
    coalesce(score, 0)                   as score,
    coalesce(num_comments, 0)            as num_comments,
    url
from unioned
where id is not null
qualify row_number() over (partition by id order by score desc nulls last) = 1
