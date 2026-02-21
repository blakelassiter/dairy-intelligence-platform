-- Extract CFTC COT positioning data from raw JSONB staging table.
-- Weekly disaggregated report showing how different trader categories
-- are positioned in dairy futures.

with raw as (
    select
        raw_data,
        ingested_at,
        row_number() over (
            partition by
                raw_data->>'report_date',
                raw_data->>'cme_symbol'
            order by ingested_at desc
        ) as rn
    from {{ source('staging', 'raw_cftc_cot') }}
)

select
    (raw_data->>'report_date')::date as report_date,
    raw_data->>'commodity' as commodity,
    raw_data->>'cme_symbol' as cme_symbol,
    (raw_data->>'open_interest')::integer as open_interest,
    (raw_data->>'producer_merchant_long')::integer as producer_merchant_long,
    (raw_data->>'producer_merchant_short')::integer as producer_merchant_short,
    (raw_data->>'swap_dealer_long')::integer as swap_dealer_long,
    (raw_data->>'swap_dealer_short')::integer as swap_dealer_short,
    (raw_data->>'managed_money_long')::integer as managed_money_long,
    (raw_data->>'managed_money_short')::integer as managed_money_short,
    (raw_data->>'other_reportable_long')::integer as other_reportable_long,
    (raw_data->>'other_reportable_short')::integer as other_reportable_short,
    (raw_data->>'nonreportable_long')::integer as nonreportable_long,
    (raw_data->>'nonreportable_short')::integer as nonreportable_short
from raw
where rn = 1
