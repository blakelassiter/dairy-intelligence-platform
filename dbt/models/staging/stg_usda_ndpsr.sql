-- Extract typed columns from AMS DataMart JSONB staging data
-- JSONB keys come from the normalized AMS schema produced by AMSDataMartClient
-- Covers both NDPSR weekly spot prices (report 2993) and FMMO monthly class prices (report 2991)

with source as (
    select * from {{ source('staging', 'raw_usda_ndpsr') }}
),

parsed as (
    select
        (raw_data->>'source_report')::varchar as source_report,
        (raw_data->>'report_id')::varchar as report_id,
        (raw_data->>'product')::varchar as product,
        (raw_data->>'report_date')::date as report_date,
        (raw_data->>'price')::numeric as price,
        (raw_data->>'sales_volume')::bigint as sales_volume,
        (raw_data->>'unit')::varchar as unit,
        (raw_data->>'frequency')::varchar as frequency,
        source,
        ingested_at
    from source
)

select
    source_report,
    report_id,
    product,
    report_date,
    price,
    sales_volume,
    unit,
    frequency,
    source,
    ingested_at
from parsed
where price is not null
