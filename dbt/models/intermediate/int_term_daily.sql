-- Daily share of posts mentioning each term. Dividing by the day's post count means
-- a busy day doesn't look like a trend for every word. Counted from int_post_terms, where
-- chain posts have already moved to memes_internet, so numerator and denominator match.
with counts as (
    select post_date, source, category, term,
           -- distinct authors where we know them, so a bot repeating a word counts once
           count(distinct coalesce(author, post_id)) as docs,
           -- distinct texts among them: 40 accounts pasting one text is one text, not 40 opinions
           count(distinct copy_id) as texts,
           sum(score)              as engagement,
           count(distinct case when format = 'chain_post' then coalesce(author, post_id) end) as chain_docs
    from {{ ref('int_post_terms') }}
    group by all
),

totals as (
    select post_date, source, category, count(distinct coalesce(author, post_id)) as total_docs
    from {{ ref('int_post_terms') }}
    group by all
)

select
    c.post_date as signal_date,
    c.source,
    c.category,
    c.term,
    c.docs,
    c.texts,
    c.chain_docs,
    c.engagement,
    t.total_docs,
    1000.0 * c.docs / t.total_docs as value    -- mentions per 1,000 posts
from counts c
join totals t using (post_date, source, category)
