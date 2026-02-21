-- Extract typed columns from raw EIA energy JSONB staging data
-- Supports WTI Crude Oil (CL) and Henry Hub Natural Gas (NG)

with source as (
    select * from {{ source('staging', 'raw_eia_energy') }}
)

select
    (raw_data->>'series_id')::varchar as series_id,
    (raw_data->>'period')::date as observation_date,
    (raw_data->>'value')::decimal(12,6) as price,
    (raw_data->>'unit')::varchar as price_unit,
    source,
    ingested_at
from source
