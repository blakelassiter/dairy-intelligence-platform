-- Dislocation scanner: identifies abnormal spreads between related instruments.
-- Monitors price relationships and flags when spreads deviate beyond 2 standard
-- deviations from their 60-day rolling average.

-- Define the monitored spread pairs as a CTE
with spread_pairs as (
    select * from (
        values
            ('Cheese-to-Milk', 'CSC', 'DC', 10.0),
            ('Butter-to-Milk', 'CB', 'GDK', 1.0),
            ('Block-to-Barrel', 'BLK', 'CSC', 1.0),
            ('Cheese-to-Whey', 'CSC', 'DY', 1.0),
            ('Class III-to-IV', 'DC', 'GDK', 1.0)
    ) as t(spread_name, instrument_a, instrument_b, unit_conversion)
),

-- Get front-month prices for each instrument and date
front_month_prices as (
    select
        commodity_symbol,
        settlement_date,
        settlement_price,
        row_number() over (
            partition by commodity_symbol, settlement_date
            order by contract_month asc
        ) as rn
    from {{ ref('mkt_daily_settlements') }}
    where contract_month >= settlement_date
      and is_price_valid = true
),

daily_prices as (
    select
        commodity_symbol,
        settlement_date,
        settlement_price
    from front_month_prices
    where rn = 1
),

-- Calculate spreads for each pair
raw_spreads as (
    select
        sp.spread_name,
        sp.instrument_a,
        sp.instrument_b,
        sp.unit_conversion,
        pa.settlement_date,
        -- For Cheese-to-Milk: convert cheese $/lb to $/cwt equivalent
        -- using yield factor (10 lbs cheese per cwt milk)
        case
            when sp.spread_name = 'Cheese-to-Milk'
            then (pa.settlement_price * sp.unit_conversion) - pb.settlement_price
            else pa.settlement_price - pb.settlement_price
        end as current_spread,
        pa.settlement_price as price_a,
        pb.settlement_price as price_b
    from spread_pairs sp
    inner join daily_prices pa
        on sp.instrument_a = pa.commodity_symbol
    inner join daily_prices pb
        on sp.instrument_b = pb.commodity_symbol
        and pa.settlement_date = pb.settlement_date
),

-- Rolling stats over 60-day window
spread_stats as (
    select
        spread_name,
        instrument_a,
        instrument_b,
        unit_conversion,
        settlement_date,
        current_spread,
        price_a,
        price_b,
        avg(current_spread) over (
            partition by spread_name
            order by settlement_date
            rows between 59 preceding and current row
        ) as rolling_avg,
        stddev(current_spread) over (
            partition by spread_name
            order by settlement_date
            rows between 59 preceding and current row
        ) as rolling_std,
        count(*) over (
            partition by spread_name
            order by settlement_date
            rows between 59 preceding and current row
        ) as window_size
    from raw_spreads
),

-- Calculate z-scores and filter to dislocations
dislocations as (
    select
        spread_name,
        instrument_a,
        instrument_b,
        settlement_date,
        current_spread,
        rolling_avg as historical_avg_spread,
        rolling_std as historical_std,
        case
            when rolling_std > 0
            then (current_spread - rolling_avg) / rolling_std
            else 0
        end as z_score,
        -- Estimate dollar value using contract size of the smaller instrument
        -- Use 20000 (CSC/DY contract size) as default for $/lb instruments
        -- Use 200000 (DC/GDK contract size) for $/cwt instruments
        abs(current_spread - rolling_avg) *
            case
                when instrument_a in ('DC', 'GDK') then 2000
                when instrument_a in ('CSC', 'BLK') then 20000
                when instrument_a in ('CB') then 20000
                when instrument_a in ('DY', 'GNF') then 44000
                else 20000
            end as estimated_value_per_unit,
        window_size
    from spread_stats
    where rolling_std is not null
      and rolling_std > 0
      and window_size >= 20
),

final as (
    select
        md5(spread_name || settlement_date::text) as dislocation_id,
        settlement_date as detection_date,
        instrument_a,
        instrument_b,
        spread_name,
        round(current_spread::numeric, 4)::decimal(12,6) as current_spread,
        round(historical_avg_spread::numeric, 4)::decimal(12,6) as historical_avg_spread,
        round(historical_std::numeric, 4)::decimal(12,6) as historical_std,
        round(z_score::numeric, 2)::decimal(8,2) as z_score,
        round(estimated_value_per_unit::numeric, 2)::decimal(16,2) as estimated_value_per_unit,
        case
            when z_score > 2 then
                spread_name || ' spread is ' || round(z_score::numeric, 1)
                || ' std devs above 60-day average. Consider reducing '
                || instrument_a || ' exposure relative to ' || instrument_b || '.'
            when z_score < -2 then
                spread_name || ' spread is ' || round(abs(z_score)::numeric, 1)
                || ' std devs below 60-day average. Consider increasing '
                || instrument_a || ' allocation relative to ' || instrument_b || '.'
            else ''
        end as suggested_action,
        (settlement_date + interval '48 hours')::timestamp with time zone as expires_at
    from dislocations
    where abs(z_score) > 2.0
)

select * from final
