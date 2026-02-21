-- AMS DataMart dairy spot and class prices with CME symbol normalization
-- Weekly NDPSR products (report 2993) + monthly FMMO class prices (report 2991)
-- Period-over-period change and rolling 4-period average for smoothed spot prices

with staged as (
    select * from {{ ref('stg_usda_ndpsr') }}
    where report_date is not null
),

-- Normalize AMS product names to CME symbols
with_symbols as (
    select
        product,
        report_date,
        price as price_per_unit,
        unit,
        frequency,
        source_report,
        case product
            when 'butter' then 'CB'
            when 'cheddar_blocks' then 'BLK'
            when 'cheddar_barrels' then 'CSC'
            when 'dry_whey' then 'DY'
            when 'nfdm' then 'GNF'
            when 'class_iii' then 'DC'
            when 'class_iv' then 'GDK'
            else null
        end as cme_symbol,
        case product
            when 'butter' then 'Cash-Settled Butter'
            when 'cheddar_blocks' then 'Block Cheese (40lb)'
            when 'cheddar_barrels' then 'Cash-Settled Cheese'
            when 'dry_whey' then 'Dry Whey'
            when 'nfdm' then 'Nonfat Dry Milk'
            when 'class_iii' then 'Class III Milk'
            when 'class_iv' then 'Class IV Milk'
            else product
        end as commodity_name,
        sales_volume,
        source,
        ingested_at
    from staged
),

-- Deduplicate: keep latest ingestion per unique key
ranked as (
    select
        *,
        row_number() over (
            partition by product, report_date
            order by ingested_at desc
        ) as rn
    from with_symbols
),

deduped as (
    select * from ranked where rn = 1
),

-- Add period-over-period change and rolling average
with_analytics as (
    select
        product,
        cme_symbol,
        commodity_name,
        report_date,
        price_per_unit,
        unit,
        frequency,
        source_report,
        sales_volume,
        -- Period-over-period change
        lag(price_per_unit) over (
            partition by product
            order by report_date
        ) as prev_price,
        round(
            (price_per_unit - lag(price_per_unit) over (
                partition by product
                order by report_date
            )) / nullif(lag(price_per_unit) over (
                partition by product
                order by report_date
            ), 0) * 100,
            2
        ) as pop_change_pct,
        -- Rolling 4-period average (smoothed spot)
        round(
            avg(price_per_unit) over (
                partition by product
                order by report_date
                rows between 3 preceding and current row
            ),
            4
        ) as rolling_4period_avg,
        source,
        ingested_at
    from deduped
)

select
    product,
    cme_symbol,
    commodity_name,
    report_date,
    price_per_unit,
    -- Backward-compatible alias for downstream models that reference price_per_lb
    price_per_unit as price_per_lb,
    unit,
    frequency,
    source_report,
    sales_volume,
    prev_price,
    pop_change_pct,
    rolling_4period_avg,
    source,
    ingested_at
from with_analytics
where cme_symbol is not null
