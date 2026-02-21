-- Validated daily settlement prices enriched with commodity specs
-- Deduplicated: if multiple rows for same commodity + date + contract_month,
-- take the latest by ingested_at

with settlements as (
    select * from {{ ref('stg_cme_settlements') }}
),

specs as (
    select * from {{ ref('commodity_specs') }}
),

-- Deduplicate: keep latest ingestion per unique key
ranked as (
    select
        s.*,
        row_number() over (
            partition by s.commodity_symbol, s.settlement_date, s.contract_month
            order by s.ingested_at desc
        ) as row_num
    from settlements s
),

deduped as (
    select * from ranked where row_num = 1
)

select
    d.commodity_symbol,
    d.contract_month,
    d.settlement_date,
    d.settlement_price,
    d.volume,
    d.open_interest,
    sp.name as commodity_name,
    sp.price_unit,
    sp.tick_size,
    sp.contract_size,
    -- Data quality flags
    d.settlement_price > 0 as is_price_valid,
    d.settlement_price between sp.tick_size and (sp.tick_size * 1000000) as is_within_range,
    d.source,
    d.ingested_at
from deduped d
left join specs sp on d.commodity_symbol = sp.symbol
