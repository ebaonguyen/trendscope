-- Latest snapshot per template per day (manual re-runs can add more than one).
select
    cast(date as date)   as signal_date,
    template_id,
    name                 as template,
    rank,
    captions,
    url
from {{ source('raw', 'imgflip_templates') }}
where name is not null and name <> ''
qualify row_number() over (partition by template_id, cast(date as date) order by fetched_at desc) = 1
