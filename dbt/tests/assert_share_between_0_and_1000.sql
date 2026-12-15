-- A term can't appear in more posts than exist that day.
select * from {{ ref('int_term_daily') }}
where value < 0 or value > 1000
