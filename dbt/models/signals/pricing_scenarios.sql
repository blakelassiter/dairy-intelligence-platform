-- Pricing scenario calculator: computes cost-based selling prices for dairy products.
-- For each product and settlement_date, derives the minimum selling price needed
-- to maintain a target profit margin given current input costs from futures markets.
--
-- Products:
--   cheddar_cheese: from Class III (DC), 10.0 lbs per cwt milk
--   butter:         from Class IV (GDK), 4.39 lbs per cwt milk
--   nfdm:           from Class IV (GDK), 8.07 lbs per cwt milk
--   dry_whey:       from Class III (DC), 5.8 lbs per cwt milk

with product_defs as (
    select * from (
        values
            ('cheddar_cheese', 'DC',  10.0,  0.25, 0.15),
            ('butter',         'GDK',  4.39, 0.25, 0.15),
            ('nfdm',           'GDK',  8.07, 0.25, 0.15),
            ('dry_whey',       'DC',   5.8,  0.25, 0.15)
    ) as t(product, source_instrument, yield_factor, processing_cost, target_margin_pct)
),

-- Front-month prices: for each instrument and settlement_date, the nearest
-- contract month that has not yet expired
front_month_prices as (
    select
        commodity_symbol,
        settlement_date,
        settlement_price,
        contract_month,
        row_number() over (
            partition by commodity_symbol, settlement_date
            order by contract_month asc
        ) as rn
    from {{ ref('mkt_daily_settlements') }}
    where contract_month >= settlement_date
      and is_price_valid = true
),

daily_front as (
    select
        commodity_symbol,
        settlement_date,
        settlement_price,
        contract_month as front_contract_month
    from front_month_prices
    where rn = 1
),

-- 3-month forward prices: contract month at least 3 months out
forward_3mo_prices as (
    select
        commodity_symbol,
        settlement_date,
        settlement_price,
        contract_month,
        row_number() over (
            partition by commodity_symbol, settlement_date
            order by contract_month asc
        ) as rn
    from {{ ref('mkt_daily_settlements') }}
    where contract_month >= settlement_date + interval '3 months'
      and is_price_valid = true
),

daily_3mo as (
    select
        commodity_symbol,
        settlement_date,
        settlement_price as forward_3mo_price
    from forward_3mo_prices
    where rn = 1
),

-- Join products with front-month milk prices to get cost basis
cost_basis as (
    select
        pd.product,
        pd.source_instrument,
        pd.yield_factor,
        pd.processing_cost,
        pd.target_margin_pct,
        df.settlement_date,
        df.settlement_price as milk_price_cwt,
        -- Milk cost per lb of product = milk price per cwt / yield factor
        round((df.settlement_price / pd.yield_factor)::numeric, 6) as milk_cost_per_lb,
        pd.processing_cost as processing_cost_per_lb,
        round((df.settlement_price / pd.yield_factor + pd.processing_cost)::numeric, 6)
            as total_cost_per_lb
    from product_defs pd
    inner join daily_front df
        on pd.source_instrument = df.commodity_symbol
),

-- Compute recommended quote: total_cost / (1 - target_margin_pct)
with_quotes as (
    select
        cb.*,
        round(
            (cb.total_cost_per_lb / (1 - cb.target_margin_pct))::numeric, 6
        ) as recommended_quote
    from cost_basis cb
),

-- Get spot proxy (front-month futures for each product's instrument)
-- and 3-month forward
with_market as (
    select
        wq.*,
        df.settlement_price as current_spot_proxy,
        d3.forward_3mo_price as forward_3mo
    from with_quotes wq
    inner join daily_front df
        on wq.source_instrument = df.commodity_symbol
        and wq.settlement_date = df.settlement_date
    left join daily_3mo d3
        on wq.source_instrument = d3.commodity_symbol
        and wq.settlement_date = d3.settlement_date
),

-- Calculate cost trend and quote validity from 10-day price history
cost_changes as (
    select
        product,
        settlement_date,
        total_cost_per_lb,
        lag(total_cost_per_lb, 10) over (
            partition by product order by settlement_date
        ) as cost_10d_ago,
        -- Daily change rate for volatility calculation
        abs(
            total_cost_per_lb - lag(total_cost_per_lb, 1) over (
                partition by product order by settlement_date
            )
        ) as daily_abs_change
    from with_market
),

avg_daily_change as (
    select
        product,
        settlement_date,
        -- Average daily absolute change over last 10 days
        avg(daily_abs_change) over (
            partition by product
            order by settlement_date
            rows between 9 preceding and current row
        ) as avg_daily_abs_change,
        cost_10d_ago,
        total_cost_per_lb
    from cost_changes
),

trend_and_validity as (
    select
        adc.product,
        adc.settlement_date,
        -- Cost trend: compare current cost to 10 days ago
        case
            when adc.cost_10d_ago is null then 'stable'
            when adc.cost_10d_ago > 0
                and (adc.total_cost_per_lb - adc.cost_10d_ago) / adc.cost_10d_ago > 0.01
            then 'rising'
            when adc.cost_10d_ago > 0
                and (adc.cost_10d_ago - adc.total_cost_per_lb) / adc.cost_10d_ago > 0.01
            then 'falling'
            else 'stable'
        end as cost_trend,
        -- Quote validity: days before cost shifts by more than 1%
        -- If avg daily change is zero or null, max validity (14 days)
        case
            when adc.avg_daily_abs_change is null or adc.avg_daily_abs_change = 0
            then 14
            else greatest(1, least(14,
                floor(adc.total_cost_per_lb * 0.01 / adc.avg_daily_abs_change)::int
            ))
        end as quote_valid_days
    from avg_daily_change adc
),

final as (
    select
        md5(wm.product || wm.settlement_date::text) as scenario_id,
        wm.product,
        wm.settlement_date as calculation_date,
        round(wm.total_cost_per_lb::numeric, 6)::decimal(12,6) as cost_basis_per_unit,
        wm.target_margin_pct::decimal(5,2) as target_margin_pct,
        round(wm.recommended_quote::numeric, 6)::decimal(12,6) as recommended_quote,
        coalesce(tv.quote_valid_days, 14) as quote_valid_days,
        round(wm.milk_cost_per_lb::numeric, 6)::decimal(12,6) as milk_cost_per_lb,
        wm.processing_cost_per_lb::decimal(12,6) as processing_cost_per_lb,
        round(wm.total_cost_per_lb::numeric, 6)::decimal(12,6) as total_cost_per_lb,
        round(wm.current_spot_proxy::numeric, 6)::decimal(12,6) as current_spot_proxy,
        round(wm.forward_3mo::numeric, 6)::decimal(12,6) as forward_3mo,
        coalesce(tv.cost_trend, 'stable') as cost_trend
    from with_market wm
    left join trend_and_validity tv
        on wm.product = tv.product
        and wm.settlement_date = tv.settlement_date
)

select * from final
