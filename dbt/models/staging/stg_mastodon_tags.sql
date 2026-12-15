-- Each fetch carries 7 days of history per tag, so days overlap across runs and the newest
-- day is still filling up. Keep the latest fetch per instance/tag/day, then add up instances.
with latest as (
    select *
    from {{ source('raw', 'mastodon_tags') }}
    where tag is not null and tag <> ''
    qualify row_number() over (partition by instance, lower(tag), cast(date as date) order by fetched_at desc) = 1
)

select
    cast(date as date)   as signal_date,
    lower(tag)           as tag,
    sum(uses)            as uses,
    sum(accounts)        as accounts
from latest
group by all
