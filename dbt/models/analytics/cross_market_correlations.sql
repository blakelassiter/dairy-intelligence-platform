-- Cross-market Pearson correlations at lag offsets 0-4 months
-- Quantifies lead-lag relationships between feed costs, cold storage
-- inventory and spot prices versus dairy futures prices.
-- Six relationships are evaluated:
--   1. corn_price_vs_class_iii         (corn $/bu -> DC monthly avg)
--   2. soybean_meal_vs_class_iii       (meal $/st -> DC monthly avg)
--   3. feed_cost_index_vs_class_iii    (composite feed cost -> DC monthly avg)
--   4. cheese_inventory_vs_cheese_futures (MoM% -> CSC monthly avg)
--   5. butter_inventory_vs_butter_futures (MoM% -> CB monthly avg)
--   6. ndpsr_cheese_spot_vs_cheese_futures (PoP% -> CSC monthly avg)

with front_month_daily as (
    -- Front-month contract per commodity per settlement date
    select
        s.commodity_symbol,
        s.settlement_date,
        s.settlement_price,
        s.contract_month
    from {{ ref('mkt_daily_settlements') }} s
    inner join (
        select
            commodity_symbol,
            settlement_date,
            min(contract_month) as front_contract
        from {{ ref('mkt_daily_settlements') }}
        where contract_month >= settlement_date
          and is_price_valid = true
        group by commodity_symbol, settlement_date
    ) fm
        on s.commodity_symbol = fm.commodity_symbol
        and s.settlement_date = fm.settlement_date
        and s.contract_month = fm.front_contract
    where s.is_price_valid = true
),

monthly_futures as (
    -- Monthly average front-month settlement price per commodity
    select
        commodity_symbol,
        date_trunc('month', settlement_date)::date as price_month,
        avg(settlement_price) as avg_settlement_price
    from front_month_daily
    group by commodity_symbol, date_trunc('month', settlement_date)
),

lag_offsets as (
    select generate_series(0, 4) as lag_months
),

-- Extract each indicator series as (relationship, indicator_month, indicator_value, futures_symbol)
indicator_series as (
    -- 1. Corn price vs Class III Milk
    select
        'corn_price_vs_class_iii' as relationship,
        observation_date as indicator_month,
        corn_per_bushel::numeric as indicator_value,
        'DC' as futures_symbol
    from {{ ref('feed_cost_index') }}
    where corn_per_bushel is not null

    union all

    -- 2. Soybean meal price vs Class III Milk
    select
        'soybean_meal_vs_class_iii' as relationship,
        observation_date as indicator_month,
        meal_per_short_ton::numeric as indicator_value,
        'DC' as futures_symbol
    from {{ ref('feed_cost_index') }}
    where meal_per_short_ton is not null

    union all

    -- 3. Feed cost index vs Class III Milk
    select
        'feed_cost_index_vs_class_iii' as relationship,
        observation_date as indicator_month,
        monthly_feed_cost_per_cow::numeric as indicator_value,
        'DC' as futures_symbol
    from {{ ref('feed_cost_index') }}
    where monthly_feed_cost_per_cow is not null

    union all

    -- 4. Cheese inventory MoM% vs Cheese futures
    select
        'cheese_inventory_vs_cheese_futures' as relationship,
        report_date as indicator_month,
        mom_change_pct::numeric as indicator_value,
        'CSC' as futures_symbol
    from {{ ref('cold_storage_analysis') }}
    where commodity_desc = 'CHEESE'
      and mom_change_pct is not null

    union all

    -- 5. Butter inventory MoM% vs Butter futures
    select
        'butter_inventory_vs_butter_futures' as relationship,
        report_date as indicator_month,
        mom_change_pct::numeric as indicator_value,
        'CB' as futures_symbol
    from {{ ref('cold_storage_analysis') }}
    where commodity_desc = 'BUTTER'
      and mom_change_pct is not null

    union all

    -- 6. NDPSR cheese spot PoP% vs Cheese futures
    select
        'ndpsr_cheese_spot_vs_cheese_futures' as relationship,
        date_trunc('month', report_date)::date as indicator_month,
        avg(pop_change_pct::numeric) as indicator_value,
        'CSC' as futures_symbol
    from {{ ref('mkt_ndpsr_prices') }}
    where cme_symbol = 'CSC'
      and pop_change_pct is not null
    group by date_trunc('month', report_date)
),

-- Cross join indicators with lag offsets and join to futures at lagged month
correlation_calc as (
    select
        i.relationship,
        lo.lag_months as lag_offset,
        corr(i.indicator_value, mf.avg_settlement_price::numeric)::decimal(8,4)
            as correlation,
        count(*)::integer as sample_size
    from indicator_series i
    cross join lag_offsets lo
    inner join monthly_futures mf
        on mf.commodity_symbol = i.futures_symbol
        and mf.price_month = i.indicator_month + (lo.lag_months || ' months')::interval
    group by i.relationship, lo.lag_months
    having count(*) >= 6
),

-- Mark the lag with the strongest absolute correlation per relationship
with_optimal as (
    select
        relationship,
        lag_offset,
        correlation,
        sample_size,
        case
            when abs(correlation) = max(abs(correlation)) over (
                partition by relationship
            )
            then true
            else false
        end as is_optimal_lag
    from correlation_calc
)

select
    relationship,
    lag_offset,
    correlation,
    sample_size,
    is_optimal_lag
from with_optimal
