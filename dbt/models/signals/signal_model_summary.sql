-- Aggregated signal model comparison metrics.
-- Produces per-commodity and overall summaries for each model variant
-- including hit rates at 1d/5d/20d horizons, return statistics and
-- improvement deltas relative to the 3-condition base model.

with backtest as (
    select * from {{ ref('signal_backtest') }}
    where signal_direction != 'WAIT'
),

-- Per model_variant and commodity_symbol
per_commodity as (
    select
        model_variant,
        commodity_symbol,
        count(*) as total_signals,
        count(*) filter (where signal_direction = 'BUY') as buy_count,
        count(*) filter (where signal_direction = 'SELL') as sell_count,
        round(avg(confidence_score), 3) as avg_confidence,

        -- Hit rates per horizon
        round(
            count(*) filter (where hit_1d = true)::numeric
            / nullif(count(*) filter (where hit_1d is not null), 0), 4
        ) as hit_rate_1d,
        round(
            count(*) filter (where hit_5d = true)::numeric
            / nullif(count(*) filter (where hit_5d is not null), 0), 4
        ) as hit_rate_5d,
        round(
            count(*) filter (where hit_20d = true)::numeric
            / nullif(count(*) filter (where hit_20d is not null), 0), 4
        ) as hit_rate_20d,

        -- Return statistics at 5d horizon (most useful for dairy)
        round(avg(next_5d_return) filter (where hit_5d = true), 4) as avg_return_on_hit,
        round(avg(next_5d_return) filter (where hit_5d = false), 4) as avg_return_on_miss,
        case
            when stddev(next_5d_return) > 0
            then round((avg(next_5d_return) / stddev(next_5d_return))::numeric, 4)
            else null
        end as sharpe_analog
    from backtest
    group by model_variant, commodity_symbol
),

-- Overall aggregation across all commodities
overall as (
    select
        model_variant,
        'ALL' as commodity_symbol,
        count(*) as total_signals,
        count(*) filter (where signal_direction = 'BUY') as buy_count,
        count(*) filter (where signal_direction = 'SELL') as sell_count,
        round(avg(confidence_score), 3) as avg_confidence,
        round(
            count(*) filter (where hit_1d = true)::numeric
            / nullif(count(*) filter (where hit_1d is not null), 0), 4
        ) as hit_rate_1d,
        round(
            count(*) filter (where hit_5d = true)::numeric
            / nullif(count(*) filter (where hit_5d is not null), 0), 4
        ) as hit_rate_5d,
        round(
            count(*) filter (where hit_20d = true)::numeric
            / nullif(count(*) filter (where hit_20d is not null), 0), 4
        ) as hit_rate_20d,
        round(avg(next_5d_return) filter (where hit_5d = true), 4) as avg_return_on_hit,
        round(avg(next_5d_return) filter (where hit_5d = false), 4) as avg_return_on_miss,
        case
            when stddev(next_5d_return) > 0
            then round((avg(next_5d_return) / stddev(next_5d_return))::numeric, 4)
            else null
        end as sharpe_analog
    from backtest
    group by model_variant
),

combined as (
    select * from per_commodity
    union all
    select * from overall
),

-- Join to 3-condition base hit rates for delta calculation
base_rates as (
    select
        commodity_symbol,
        hit_rate_1d as base_hit_rate_1d,
        hit_rate_5d as base_hit_rate_5d,
        hit_rate_20d as base_hit_rate_20d
    from combined
    where model_variant = '3-condition'
)

select
    c.model_variant,
    c.commodity_symbol,
    c.total_signals,
    c.buy_count,
    c.sell_count,
    c.avg_confidence,
    c.hit_rate_1d,
    c.hit_rate_5d,
    c.hit_rate_20d,
    c.avg_return_on_hit,
    c.avg_return_on_miss,
    c.sharpe_analog,
    -- Improvement vs base model (percentage point delta)
    case
        when c.model_variant = '3-condition' then 0
        else round(coalesce(c.hit_rate_1d, 0) - coalesce(br.base_hit_rate_1d, 0), 4)
    end as improvement_vs_base_1d,
    case
        when c.model_variant = '3-condition' then 0
        else round(coalesce(c.hit_rate_5d, 0) - coalesce(br.base_hit_rate_5d, 0), 4)
    end as improvement_vs_base_5d,
    case
        when c.model_variant = '3-condition' then 0
        else round(coalesce(c.hit_rate_20d, 0) - coalesce(br.base_hit_rate_20d, 0), 4)
    end as improvement_vs_base_20d
from combined c
left join base_rates br
    on c.commodity_symbol = br.commodity_symbol
