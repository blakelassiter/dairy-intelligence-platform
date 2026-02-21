-- Clean USDA price time series
-- Keeps rows with special values but flags them for data quality monitoring

with usda as (
    select * from {{ ref('stg_usda_dairy') }}
    where statisticcat_desc = 'PRICE RECEIVED'
)

select
    commodity_desc,
    state_name,
    year,
    reference_period_desc as period,
    freq_desc,
    value as price,
    unit_desc as unit,
    special_value_flag,
    raw_value,
    source,
    ingested_at
from usda
