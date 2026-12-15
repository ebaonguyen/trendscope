-- fct_term_signals must have one row per date/source/category/term.
select signal_date, source, category, term, count(*) as n
from {{ ref('fct_term_signals') }}
group by all
having count(*) > 1
