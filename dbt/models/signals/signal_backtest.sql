-- Three-way signal model backtest.
-- Reconstructs what each model variant (3-condition, 4-condition,
-- 5-condition) would have signaled on each historical date and checks
-- directional accuracy against actual price movements at 1, 5 and 20
-- trading day horizons.
--
-- 3-condition (base):     curve shape + seasonal position + crush margin
-- 4-condition (extended): base + market driver bias
-- 5-condition (full):     extended + CFTC COT institutional positioning

with base_signals as (
    select
        signal_id,
        commodity_symbol,
        signal_date,
        front_month_price,
        curve_shape,
        seasonal_deviation_pct,
        crush_margin_trend,
        market_driver_bias,
        cot_bias
    from {{ ref('trade_signals') }}
),

-- Reconstruct individual condition signals from stored descriptive columns
reconstructed as (
    select
        *,
        -- Condition 1: curve shape
        case curve_shape
            when 'contango' then 'BUY'
            when 'backwardation' then 'WAIT'
            else 'NEUTRAL'
        end as curve_signal,
        -- Condition 2: seasonal position
        case
            when seasonal_deviation_pct < -5 then 'BUY'
            when seasonal_deviation_pct > 5 then 'WAIT'
            else 'NEUTRAL'
        end as seasonal_signal,
        -- Condition 3: crush margin trend
        case crush_margin_trend
            when 'expanding' then 'BUY'
            when 'compressing' then 'WAIT'
            when 'anomaly_flagged' then 'WAIT'
            else 'NEUTRAL'
        end as margin_signal,
        -- Condition 4: market driver bias
        case market_driver_bias
            when 'bullish' then 'BUY'
            when 'bearish' then 'WAIT'
            else 'NEUTRAL'
        end as driver_signal,
        -- Condition 5: COT positioning bias
        case cot_bias
            when 'bullish' then 'BUY'
            when 'bearish' then 'WAIT'
            else 'NEUTRAL'
        end as cot_signal
    from base_signals
),

-- Count BUY and WAIT signals for each model tier
counted as (
    select
        *,
        -- 3-condition counts (curve + seasonal + margin)
        (case when curve_signal = 'BUY' then 1 else 0 end
         + case when seasonal_signal = 'BUY' then 1 else 0 end
         + case when margin_signal = 'BUY' then 1 else 0 end) as buy_3,
        (case when curve_signal = 'WAIT' then 1 else 0 end
         + case when seasonal_signal = 'WAIT' then 1 else 0 end
         + case when margin_signal = 'WAIT' then 1 else 0 end) as wait_3,
        -- 4-condition counts (+ driver)
        (case when curve_signal = 'BUY' then 1 else 0 end
         + case when seasonal_signal = 'BUY' then 1 else 0 end
         + case when margin_signal = 'BUY' then 1 else 0 end
         + case when driver_signal = 'BUY' then 1 else 0 end) as buy_4,
        (case when curve_signal = 'WAIT' then 1 else 0 end
         + case when seasonal_signal = 'WAIT' then 1 else 0 end
         + case when margin_signal = 'WAIT' then 1 else 0 end
         + case when driver_signal = 'WAIT' then 1 else 0 end) as wait_4,
        -- 5-condition counts (+ COT)
        (case when curve_signal = 'BUY' then 1 else 0 end
         + case when seasonal_signal = 'BUY' then 1 else 0 end
         + case when margin_signal = 'BUY' then 1 else 0 end
         + case when driver_signal = 'BUY' then 1 else 0 end
         + case when cot_signal = 'BUY' then 1 else 0 end) as buy_5,
        (case when curve_signal = 'WAIT' then 1 else 0 end
         + case when seasonal_signal = 'WAIT' then 1 else 0 end
         + case when margin_signal = 'WAIT' then 1 else 0 end
         + case when driver_signal = 'WAIT' then 1 else 0 end
         + case when cot_signal = 'WAIT' then 1 else 0 end) as wait_5,
        (case when curve_signal = 'NEUTRAL' then 1 else 0 end
         + case when seasonal_signal = 'NEUTRAL' then 1 else 0 end
         + case when margin_signal = 'NEUTRAL' then 1 else 0 end
         + case when driver_signal = 'NEUTRAL' then 1 else 0 end
         + case when cot_signal = 'NEUTRAL' then 1 else 0 end) as neutral_5
    from reconstructed
),

-- Score all three model variants
scored as (
    select
        *,
        -----------------------------------------------------------
        -- 3-condition: 3 aligned = strong, 2 aligned = weak, else WAIT
        -----------------------------------------------------------
        case
            when buy_3 = 3 then 'BUY'
            when buy_3 = 2 then 'BUY'
            when wait_3 = 3 then 'SELL'
            when wait_3 = 2 then 'SELL'
            else 'WAIT'
        end as dir_3,
        case
            when buy_3 = 3 or wait_3 = 3 then 0.90
            when buy_3 = 2 and wait_3 = 0 then 0.70
            when buy_3 = 2 and wait_3 = 1 then 0.55
            when wait_3 = 2 and buy_3 = 0 then 0.70
            when wait_3 = 2 and buy_3 = 1 then 0.55
            else 0.50
        end::decimal(3,2) as conf_3,

        -----------------------------------------------------------
        -- 4-condition scoring
        -----------------------------------------------------------
        case
            when buy_4 >= 3 then 'BUY'
            when buy_4 = 2 and wait_4 <= 1 then 'BUY'
            when wait_4 >= 3 then 'SELL'
            when wait_4 = 2 and buy_4 <= 1 then 'SELL'
            else 'WAIT'
        end as dir_4,
        case
            when buy_4 = 4 or wait_4 = 4 then 0.95
            when (buy_4 = 3 and wait_4 = 0)
                or (wait_4 = 3 and buy_4 = 0) then 0.85
            when (buy_4 = 3 and wait_4 = 1)
                or (wait_4 = 3 and buy_4 = 1) then 0.70
            when (buy_4 = 2 and wait_4 = 0)
                or (wait_4 = 2 and buy_4 = 0) then 0.65
            when (buy_4 = 2 and wait_4 = 1)
                or (wait_4 = 2 and buy_4 = 1) then 0.55
            else 0.50
        end::decimal(3,2) as conf_4,

        -----------------------------------------------------------
        -- 5-condition scoring (replicates current trade_signals.sql)
        -----------------------------------------------------------
        case
            when buy_5 = 5 then 'BUY'
            when buy_5 = 4 and neutral_5 = 1 then 'BUY'
            when buy_5 = 4 and wait_5 = 1 then 'BUY'
            when buy_5 = 3 and neutral_5 = 2 then 'BUY'
            when buy_5 = 3 and neutral_5 = 1 and wait_5 = 1 then 'BUY'
            when wait_5 = 5 then 'SELL'
            when wait_5 = 4 and neutral_5 = 1 then 'SELL'
            when wait_5 = 4 and buy_5 = 1 then 'SELL'
            when wait_5 = 3 and neutral_5 = 2 then 'SELL'
            when wait_5 = 3 and neutral_5 = 1 and buy_5 = 1 then 'SELL'
            when wait_5 = 3 and buy_5 = 2 then 'SELL'
            when buy_5 = 2 and wait_5 = 0 then 'BUY'
            when wait_5 = 2 and buy_5 = 0 then 'SELL'
            else 'WAIT'
        end as dir_5,
        case
            when buy_5 = 5 or wait_5 = 5 then 0.95
            when buy_5 = 4 and neutral_5 = 1 then 0.90
            when wait_5 = 4 and neutral_5 = 1 then 0.90
            when buy_5 = 4 and wait_5 = 1 then 0.80
            when wait_5 = 4 and buy_5 = 1 then 0.80
            when buy_5 = 3 and neutral_5 = 2 then 0.75
            when wait_5 = 3 and neutral_5 = 2 then 0.75
            when buy_5 = 3 and neutral_5 = 1 and wait_5 = 1 then 0.65
            when wait_5 = 3 and neutral_5 = 1 and buy_5 = 1 then 0.65
            when buy_5 = 3 and wait_5 = 2 then 0.55
            when wait_5 = 3 and buy_5 = 2 then 0.55
            when buy_5 = 2 and wait_5 = 0 then 0.50
            when wait_5 = 2 and buy_5 = 0 then 0.50
            else 0.50
        end::decimal(3,2) as conf_5
    from counted
),

-- Front-month settlement price per commodity per trading date
front_month_prices as (
    select distinct on (commodity_symbol, settlement_date)
        commodity_symbol,
        settlement_date,
        settlement_price
    from {{ ref('mkt_daily_settlements') }}
    where is_price_valid = true
      and contract_month >= settlement_date
    order by commodity_symbol, settlement_date, contract_month asc
),

-- Join to future settlement prices at 1, 5 and 20 trading day horizons
with_returns as (
    select
        s.signal_id,
        s.commodity_symbol,
        s.signal_date,
        s.front_month_price as price_at_signal,
        s.curve_shape,
        s.seasonal_deviation_pct,
        s.crush_margin_trend,
        s.market_driver_bias,
        s.cot_bias,
        s.dir_3, s.conf_3,
        s.dir_4, s.conf_4,
        s.dir_5, s.conf_5,
        -- Returns as percentage of signal-day price
        case when s.front_month_price > 0
            then round(((nd1.settlement_price - s.front_month_price)
                 / s.front_month_price * 100)::numeric, 4)
        end as next_1d_return,
        case when s.front_month_price > 0
            then round(((nd5.settlement_price - s.front_month_price)
                 / s.front_month_price * 100)::numeric, 4)
        end as next_5d_return,
        case when s.front_month_price > 0
            then round(((nd20.settlement_price - s.front_month_price)
                 / s.front_month_price * 100)::numeric, 4)
        end as next_20d_return
    from scored s
    -- 1 trading day after signal
    left join lateral (
        select fmp.settlement_price
        from front_month_prices fmp
        where fmp.commodity_symbol = s.commodity_symbol
          and fmp.settlement_date > s.signal_date
        order by fmp.settlement_date asc
        limit 1
    ) nd1 on true
    -- 5 trading days after signal
    left join lateral (
        select fmp.settlement_price
        from front_month_prices fmp
        where fmp.commodity_symbol = s.commodity_symbol
          and fmp.settlement_date > s.signal_date
        order by fmp.settlement_date asc
        offset 4 limit 1
    ) nd5 on true
    -- 20 trading days after signal
    left join lateral (
        select fmp.settlement_price
        from front_month_prices fmp
        where fmp.commodity_symbol = s.commodity_symbol
          and fmp.settlement_date > s.signal_date
        order by fmp.settlement_date asc
        offset 19 limit 1
    ) nd20 on true
),

-- Helper to classify hits for a given direction and return
-- Stack into long format: one row per model variant per signal
stacked as (
    -- 3-condition variant
    select
        signal_date,
        commodity_symbol,
        '3-condition'::text as model_variant,
        dir_3 as signal_direction,
        conf_3 as confidence_score,
        price_at_signal,
        next_1d_return,
        next_5d_return,
        next_20d_return,
        curve_shape,
        seasonal_deviation_pct,
        crush_margin_trend,
        market_driver_bias,
        cot_bias
    from with_returns

    union all

    -- 4-condition variant
    select
        signal_date,
        commodity_symbol,
        '4-condition'::text as model_variant,
        dir_4 as signal_direction,
        conf_4 as confidence_score,
        price_at_signal,
        next_1d_return,
        next_5d_return,
        next_20d_return,
        curve_shape,
        seasonal_deviation_pct,
        crush_margin_trend,
        market_driver_bias,
        cot_bias
    from with_returns

    union all

    -- 5-condition variant
    select
        signal_date,
        commodity_symbol,
        '5-condition'::text as model_variant,
        dir_5 as signal_direction,
        conf_5 as confidence_score,
        price_at_signal,
        next_1d_return,
        next_5d_return,
        next_20d_return,
        curve_shape,
        seasonal_deviation_pct,
        crush_margin_trend,
        market_driver_bias,
        cot_bias
    from with_returns
)

select
    signal_date,
    commodity_symbol,
    model_variant,
    signal_direction,
    confidence_score,
    price_at_signal,
    next_1d_return,
    next_5d_return,
    next_20d_return,
    -- Hit classification per horizon
    case
        when signal_direction = 'WAIT' then null
        when signal_direction = 'BUY' and next_1d_return > 0 then true
        when signal_direction = 'SELL' and next_1d_return < 0 then true
        when next_1d_return is null then null
        else false
    end as hit_1d,
    case
        when signal_direction = 'WAIT' then null
        when signal_direction = 'BUY' and next_5d_return > 0 then true
        when signal_direction = 'SELL' and next_5d_return < 0 then true
        when next_5d_return is null then null
        else false
    end as hit_5d,
    case
        when signal_direction = 'WAIT' then null
        when signal_direction = 'BUY' and next_20d_return > 0 then true
        when signal_direction = 'SELL' and next_20d_return < 0 then true
        when next_20d_return is null then null
        else false
    end as hit_20d,
    curve_shape,
    seasonal_deviation_pct,
    crush_margin_trend,
    market_driver_bias,
    cot_bias
from stacked
