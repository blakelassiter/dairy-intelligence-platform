-- Clean USDA production time series
-- Filters to PRODUCTION records only, excludes special value rows

with usda as (
    select * from {{ ref('stg_usda_dairy') }}
    where statisticcat_desc = 'PRODUCTION'
)

select
    commodity_desc,
    state_name,
    year,
    reference_period_desc as period,
    freq_desc,
    value as production_value,
    unit_desc as unit,
    source,
    ingested_at
from usda
where value is not null
