-- Extract typed columns from raw USDA JSONB staging data
-- JSONB keys come from USDARecord.model_dump(mode="json")

with source as (
    select * from {{ source('staging', 'raw_usda_dairy') }}
)

select
    (raw_data->>'commodity_desc')::varchar as commodity_desc,
    (raw_data->>'statisticcat_desc')::varchar as statisticcat_desc,
    (raw_data->>'unit_desc')::varchar as unit_desc,
    (raw_data->>'state_name')::varchar as state_name,
    (raw_data->>'year')::integer as year,
    (raw_data->>'freq_desc')::varchar as freq_desc,
    (raw_data->>'reference_period_desc')::varchar as reference_period_desc,
    {{ parse_usda_value("raw_data->>'raw_value'") }} as value,
    {{ usda_special_value_flag("raw_data->>'raw_value'") }} as special_value_flag,
    (raw_data->>'raw_value')::varchar as raw_value,
    source,
    ingested_at
from source
