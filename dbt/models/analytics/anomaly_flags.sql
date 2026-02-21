-- Flag settlement prices that deviate significantly from recent history.
-- Uses a 30-day rolling window to calculate mean and standard deviation,
-- then flags any price where |price - rolling_avg| > 2 * rolling_std.

with rolling_stats as (
    select
        commodity_symbol,
        settlement_date,
        contract_month,
        settlement_price,
        avg(settlement_price) over (
            partition by commodity_symbol, contract_month
            order by settlement_date
            rows between 29 preceding and current row
        ) as rolling_30d_avg,
        stddev(settlement_price) over (
            partition by commodity_symbol, contract_month
            order by settlement_date
            rows between 29 preceding and current row
        ) as rolling_30d_std
    from {{ ref('mkt_daily_settlements') }}
    where is_price_valid = true
)

select
    commodity_symbol,
    settlement_date,
    contract_month,
    settlement_price,
    rolling_30d_avg,
    rolling_30d_std,
    case
        when rolling_30d_std is not null and rolling_30d_std > 0
        then (settlement_price - rolling_30d_avg) / rolling_30d_std
        else 0
    end as z_score,
    case
        when rolling_30d_std is not null
            and rolling_30d_std > 0
            and abs(settlement_price - rolling_30d_avg) > 2 * rolling_30d_std
        then true
        else false
    end as is_anomaly
from rolling_stats
