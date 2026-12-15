-- Each fetch repeats 7 days of history; stg_mastodon_tags must keep one row per day and tag,
-- or overlapping fetches would double-count accounts.
select signal_date, tag, count(*) as n
from {{ ref('stg_mastodon_tags') }}
group by all
having count(*) > 1
