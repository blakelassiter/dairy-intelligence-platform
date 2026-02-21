-- Rule-based trade signal engine.
-- For each commodity and settlement_date, evaluates five conditions
-- (curve shape, seasonal position, margin trend, market driver bias,
-- institutional positioning) and combines them into a directional
-- signal with confidence score.

with front_back as (
    -- Get front-month and ~12-month deferred prices for curve shape analysis
    select
        commodity_symbol,
        settlement_date,
        min(case when contract_month >= settlement_date then contract_month end) as front_contract,
        min(case
            when contract_month >= settlement_date + interval '11 months'
            then contract_month
        end) as back_contract
    from {{ ref('mkt_daily_settlements') }}
    where is_price_valid = true
    group by commodity_symbol, settlement_date
),

front_prices as (
    select
        fb.commodity_symbol,
        fb.settlement_date,
        s.settlement_price as front_month_price,
        fb.back_contract
    from front_back fb
    inner join {{ ref('mkt_daily_settlements') }} s
        on fb.commodity_symbol = s.commodity_symbol
        and fb.settlement_date = s.settlement_date
        and fb.front_contract = s.contract_month
        and s.is_price_valid = true
    where fb.front_contract is not null
),

back_prices as (
    select
        fp.commodity_symbol,
        fp.settlement_date,
        fp.front_month_price,
        s.settlement_price as back_month_price
    from front_prices fp
    inner join {{ ref('mkt_daily_settlements') }} s
        on fp.commodity_symbol = s.commodity_symbol
        and fp.settlement_date = s.settlement_date
        and fp.back_contract = s.contract_month
        and s.is_price_valid = true
),

curve_shape as (
    select
        commodity_symbol,
        settlement_date,
        front_month_price,
        back_month_price,
        case
            when front_month_price > 0
                and (back_month_price - front_month_price) / front_month_price > 0.03
            then 'contango'
            when front_month_price > 0
                and (front_month_price - back_month_price) / front_month_price > 0.03
            then 'backwardation'
            else 'flat'
        end as shape,
        case
            when front_month_price > 0
                and (back_month_price - front_month_price) / front_month_price > 0.03
            then 'BUY'
            when front_month_price > 0
                and (front_month_price - back_month_price) / front_month_price > 0.03
            then 'WAIT'
            else 'NEUTRAL'
        end as curve_signal
    from back_prices
),

-- Condition 2: seasonal position from curve_seasonality
seasonal as (
    select
        commodity_symbol,
        settlement_date,
        avg(deviation_pct) as avg_deviation_pct,
        case
            when avg(deviation_pct) < -5 then 'BUY'
            when avg(deviation_pct) > 5 then 'WAIT'
            else 'NEUTRAL'
        end as seasonal_signal
    from {{ ref('curve_seasonality') }}
    group by commodity_symbol, settlement_date
),

-- Condition 3a: crush margin trend for instruments in the crush (DC, CSC, DY)
margin_trend as (
    select
        settlement_date,
        avg(crush_margin) as current_avg_margin,
        avg(crush_margin) - lag(avg(crush_margin), 10) over (
            order by settlement_date
        ) as margin_10d_change
    from {{ ref('crush_margins') }}
    group by settlement_date
),

margin_signal as (
    select
        settlement_date,
        case
            when margin_10d_change > 0.50 then 'expanding'
            when margin_10d_change < -0.50 then 'compressing'
            else 'stable'
        end as crush_margin_trend,
        case
            when margin_10d_change > 0.50 then 'BUY'
            when margin_10d_change < -0.50 then 'WAIT'
            else 'NEUTRAL'
        end as margin_signal_dir
    from margin_trend
),

-- Condition 3b: anomaly flag for non-crush instruments (DY, GNF, BLK, GDK, CB)
anomaly_signal as (
    select
        commodity_symbol,
        settlement_date,
        bool_or(is_anomaly) as has_anomaly
    from {{ ref('anomaly_flags') }}
    group by commodity_symbol, settlement_date
),

-- Condition 4: market driver bias from cross-market correlations
driver_signal as (
    select
        affected_instrument as commodity_symbol,
        directional_bias,
        case
            when directional_bias = 'bullish' then 'BUY'
            when directional_bias = 'bearish' then 'WAIT'
            else 'NEUTRAL'
        end as driver_signal_dir,
        abs(correlation::numeric) as abs_correlation,
        driver
    from {{ ref('market_drivers') }}
),

-- Pick the strongest driver per instrument (highest absolute correlation)
strongest_driver as (
    select
        commodity_symbol,
        directional_bias,
        driver_signal_dir,
        driver,
        row_number() over (
            partition by commodity_symbol
            order by abs_correlation desc
        ) as rn
    from driver_signal
),

best_driver as (
    select
        commodity_symbol,
        directional_bias,
        driver_signal_dir,
        driver
    from strongest_driver
    where rn = 1
),

-- Condition 5: institutional positioning from CFTC COT data
cot_signal as (
    select
        cme_symbol as commodity_symbol,
        directional_bias as cot_bias,
        case
            when managed_money_extreme_long and producer_merchant_extreme_short
                then 'WAIT'
            when managed_money_extreme_short and producer_merchant_extreme_long
                then 'BUY'
            else 'NEUTRAL'
        end as cot_signal_dir
    from {{ ref('cot_analysis') }}
),

-- Combine all signals
combined as (
    select
        cs.commodity_symbol,
        cs.settlement_date,
        cs.front_month_price,
        cs.back_month_price,
        cs.shape as curve_shape,
        cs.curve_signal,
        coalesce(s.seasonal_signal, 'NEUTRAL') as seasonal_signal,
        coalesce(s.avg_deviation_pct, 0) as seasonal_deviation_pct,
        -- Use margin trend for crush-participating instruments, anomaly for others
        case
            when cs.commodity_symbol in ('DC', 'CSC', 'DY')
            then coalesce(ms.crush_margin_trend, 'stable')
            else case
                when coalesce(an.has_anomaly, false) then 'anomaly_flagged'
                else 'stable'
            end
        end as crush_margin_trend,
        case
            when cs.commodity_symbol in ('DC', 'CSC', 'DY')
            then coalesce(ms.margin_signal_dir, 'NEUTRAL')
            else case
                when coalesce(an.has_anomaly, false) then 'WAIT'
                else 'NEUTRAL'
            end
        end as margin_signal,
        coalesce(bd.driver_signal_dir, 'NEUTRAL') as driver_signal,
        coalesce(bd.directional_bias, 'neutral') as market_driver_bias,
        coalesce(cot.cot_signal_dir, 'NEUTRAL') as cot_signal,
        coalesce(cot.cot_bias, 'neutral') as cot_bias
    from curve_shape cs
    left join seasonal s
        on cs.commodity_symbol = s.commodity_symbol
        and cs.settlement_date = s.settlement_date
    left join margin_signal ms
        on cs.settlement_date = ms.settlement_date
    left join anomaly_signal an
        on cs.commodity_symbol = an.commodity_symbol
        and cs.settlement_date = an.settlement_date
    left join best_driver bd
        on cs.commodity_symbol = bd.commodity_symbol
    left join cot_signal cot
        on cs.commodity_symbol = cot.commodity_symbol
),

-- Score the combined signals (5 conditions)
scored as (
    select
        *,
        -- Count BUY, WAIT and NEUTRAL signals across 5 conditions
        (case when curve_signal = 'BUY' then 1 else 0 end
         + case when seasonal_signal = 'BUY' then 1 else 0 end
         + case when margin_signal = 'BUY' then 1 else 0 end
         + case when driver_signal = 'BUY' then 1 else 0 end
         + case when cot_signal = 'BUY' then 1 else 0 end) as buy_count,
        (case when curve_signal = 'WAIT' then 1 else 0 end
         + case when seasonal_signal = 'WAIT' then 1 else 0 end
         + case when margin_signal = 'WAIT' then 1 else 0 end
         + case when driver_signal = 'WAIT' then 1 else 0 end
         + case when cot_signal = 'WAIT' then 1 else 0 end) as wait_count,
        (case when curve_signal = 'NEUTRAL' then 1 else 0 end
         + case when seasonal_signal = 'NEUTRAL' then 1 else 0 end
         + case when margin_signal = 'NEUTRAL' then 1 else 0 end
         + case when driver_signal = 'NEUTRAL' then 1 else 0 end
         + case when cot_signal = 'NEUTRAL' then 1 else 0 end) as neutral_count
    from combined
),

final as (
    select
        md5(commodity_symbol || settlement_date::text) as signal_id,
        commodity_symbol,
        settlement_date as signal_date,
        case
            when buy_count = 5 then 'BUY'
            when buy_count = 4 and neutral_count = 1 then 'BUY'
            when buy_count = 4 and wait_count = 1 then 'BUY'
            when buy_count = 3 and neutral_count = 2 then 'BUY'
            when buy_count = 3 and neutral_count = 1 and wait_count = 1 then 'BUY'
            when wait_count = 5 then 'SELL'
            when wait_count = 4 and neutral_count = 1 then 'SELL'
            when wait_count = 4 and buy_count = 1 then 'SELL'
            when wait_count = 3 and neutral_count = 2 then 'SELL'
            when wait_count = 3 and neutral_count = 1 and buy_count = 1 then 'SELL'
            when wait_count = 3 and buy_count = 2 then 'SELL'
            when buy_count = 2 and wait_count = 0 then 'BUY'
            when wait_count = 2 and buy_count = 0 then 'SELL'
            else 'WAIT'
        end as direction,
        case
            -- 5 aligned
            when buy_count = 5 or wait_count = 5 then 0.95
            -- 4 aligned + 1 neutral
            when buy_count = 4 and neutral_count = 1 then 0.90
            when wait_count = 4 and neutral_count = 1 then 0.90
            -- 4 aligned + 1 opposed
            when buy_count = 4 and wait_count = 1 then 0.80
            when wait_count = 4 and buy_count = 1 then 0.80
            -- 3 aligned + 2 neutral
            when buy_count = 3 and neutral_count = 2 then 0.75
            when wait_count = 3 and neutral_count = 2 then 0.75
            -- 3 aligned + 1 neutral + 1 opposed
            when buy_count = 3 and neutral_count = 1 and wait_count = 1 then 0.65
            when wait_count = 3 and neutral_count = 1 and buy_count = 1 then 0.65
            -- 3 aligned + 2 opposed
            when buy_count = 3 and wait_count = 2 then 0.55
            when wait_count = 3 and buy_count = 2 then 0.55
            -- 2 aligned
            when buy_count = 2 and wait_count = 0 then 0.50
            when wait_count = 2 and buy_count = 0 then 0.50
            else 0.50
        end::decimal(3,2) as confidence,
        -- Build rationale string
        commodity_symbol
            || ' curve in ' || curve_shape
            || ' (front $' || round(front_month_price::numeric, 2)
            || ', 12mo $' || round(back_month_price::numeric, 2) || '). '
            || 'Price ' || abs(round(seasonal_deviation_pct::numeric, 1)) || '% '
            || case
                when seasonal_deviation_pct < 0 then 'below'
                when seasonal_deviation_pct > 0 then 'above'
                else 'at'
            end
            || ' seasonal average. '
            || 'Crush margin ' || crush_margin_trend || '. '
            || 'Market driver ' || market_driver_bias || '. '
            || 'COT positioning ' || cot_bias || '.'
        as rationale,
        (settlement_date + interval '24 hours')::timestamp with time zone as expires_at,
        curve_shape,
        round(seasonal_deviation_pct::numeric, 2)::decimal(8,2) as seasonal_deviation_pct,
        crush_margin_trend,
        front_month_price,
        back_month_price,
        market_driver_bias,
        cot_bias
    from scored
)

select * from final
