-- Extract typed columns from raw USDA cold storage JSONB staging data
-- JSONB keys come from USDARecord.model_dump(mode="json")
-- Constructs a report_date from year + reference_period_desc (month abbreviation)

with source as (
    select * from {{ source('staging', 'raw_usda_cold_storage') }}
),

parsed as (
    select
        (raw_data->>'commodity_desc')::varchar as commodity_desc,
        (raw_data->>'short_desc')::varchar as short_desc,
        (raw_data->>'statisticcat_desc')::varchar as statisticcat_desc,
        (raw_data->>'unit_desc')::varchar as unit_desc,
        (raw_data->>'state_name')::varchar as state_name,
        (raw_data->>'year')::integer as year,
        (raw_data->>'freq_desc')::varchar as freq_desc,
        (raw_data->>'reference_period_desc')::varchar as reference_period_desc,
        {{ parse_usda_value("raw_data->>'raw_value'") }} as stocks_lbs,
        {{ usda_special_value_flag("raw_data->>'raw_value'") }} as special_value_flag,
        (raw_data->>'raw_value')::varchar as raw_value,
        source,
        ingested_at
    from source
)

select
    commodity_desc,
    short_desc,
    statisticcat_desc,
    unit_desc,
    state_name,
    year,
    freq_desc,
    reference_period_desc,
    stocks_lbs,
    special_value_flag,
    raw_value,
    -- Construct report_date from year + month abbreviation
    -- Seed data uses 'JAN', live NASS uses 'END OF JAN'
    case
        when reference_period_desc in ('JAN', 'END OF JAN') then make_date(year, 1, 1)
        when reference_period_desc in ('FEB', 'END OF FEB') then make_date(year, 2, 1)
        when reference_period_desc in ('MAR', 'END OF MAR') then make_date(year, 3, 1)
        when reference_period_desc in ('APR', 'END OF APR') then make_date(year, 4, 1)
        when reference_period_desc in ('MAY', 'END OF MAY') then make_date(year, 5, 1)
        when reference_period_desc in ('JUN', 'END OF JUN') then make_date(year, 6, 1)
        when reference_period_desc in ('JUL', 'END OF JUL') then make_date(year, 7, 1)
        when reference_period_desc in ('AUG', 'END OF AUG') then make_date(year, 8, 1)
        when reference_period_desc in ('SEP', 'END OF SEP') then make_date(year, 9, 1)
        when reference_period_desc in ('OCT', 'END OF OCT') then make_date(year, 10, 1)
        when reference_period_desc in ('NOV', 'END OF NOV') then make_date(year, 11, 1)
        when reference_period_desc in ('DEC', 'END OF DEC') then make_date(year, 12, 1)
        else null
    end as report_date,
    source,
    ingested_at
from parsed
where stocks_lbs is not null
  and statisticcat_desc in ('STOCKS IN COLD STORAGE', 'STOCKS')
