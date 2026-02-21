-- FRED treasury rate time series
-- Long format: observation_date, series_id, rate_value
-- Filters out NULL values (FRED missing data)

with rates as (
    select * from {{ ref('stg_fred_rates') }}
)

select
    series_id,
    observation_date,
    value as rate_value,
    source,
    ingested_at
from rates
where value is not null
  and series_id in ('DGS3MO', 'DGS1', 'DGS2', 'DGS5', 'DGS10')
