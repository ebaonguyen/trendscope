-- General-interest discovery: views of every article that reached the daily top 1000.
select signal_date, 'wikipedia_top' as source, 'general' as category, term,
       views::double as value, null as docs
from {{ ref('stg_wiki_top') }}
where term not like 'Special:%' and term not like 'Wikipedia:%' and term <> 'Main Page'
