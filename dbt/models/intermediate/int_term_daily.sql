-- Daily share of posts mentioning each term. Dividing by the day's post count means
-- a busy day doesn't look like a trend for every word.
with counts as (
    select post_date, source, category, term,
           -- distinct authors where we know them, so a bot repeating a word counts once
           count(distinct coalesce(author, post_id)) as docs,
           sum(score)              as engagement
    from {{ ref('int_post_terms') }}
    group by all
),

totals as (
    select post_date, source, category, count(distinct coalesce(author, post_id)) as total_docs
    from {{ ref('stg_posts') }}
    group by all
)

select
    c.post_date as signal_date,
    c.source,
    c.category,
    c.term,
    c.docs,
    c.engagement,
    t.total_docs,
    1000.0 * c.docs / t.total_docs as value    -- mentions per 1,000 posts
from counts c
join totals t using (post_date, source, category)
