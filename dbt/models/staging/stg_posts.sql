-- A table, not a view: six models, the dbt tests and the ML step all read it, so scan the raw files once.
{{ config(materialized="table") }}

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
    -- who posted it, so one account spamming a word counts once (see int_term_daily)
    case source
        when 'bluesky' then regexp_extract(url, 'profile/([^/]+)/', 1)
        when 'youtube' then channel
    end                                  as author,
    created_at,
    cast(created_at as date)             as post_date,
    coalesce(title, '')                  as title,
    -- ' | ' keeps phrases inside one field. YouTube bodies hold tags, hashtags and a cleaned description, so keep more.
    coalesce(title, '') || ' | ' || left(coalesce(body, ''), case when source = 'youtube' then 600 else 200 end) as text,
    coalesce(score, 0)                   as score,
    coalesce(num_comments, 0)            as num_comments,
    url
from unioned
where id is not null
qualify row_number() over (partition by id order by score desc nulls last) = 1
