-- Extract typed columns from raw FRED JSONB staging data
-- JSONB keys: series_id, observation_date, value

with source as (
    select * from {{ source('staging', 'raw_fred_rates') }}
)

select
    (raw_data->>'series_id')::varchar as series_id,
    (raw_data->>'observation_date')::date as observation_date,
    (raw_data->>'value')::decimal(12,4) as value,
    source,
    ingested_at
from source
where raw_data->>'value' is not null
