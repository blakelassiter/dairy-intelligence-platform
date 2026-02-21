-- Compare current prices to historical average for the same calendar month.
-- Identifies seasonal patterns in commodity pricing by measuring deviation
-- from the historical mean for each month of the year.

with historical_stats as (
    select
        commodity_symbol,
        extract(month from contract_month)::int as calendar_month,
        avg(settlement_price) as historical_avg_price,
        stddev(settlement_price) as historical_std
    from {{ ref('mkt_daily_settlements') }}
    where is_price_valid = true
    group by commodity_symbol, extract(month from contract_month)::int
),

current_settlements as (
    select
        commodity_symbol,
        settlement_date,
        contract_month,
        settlement_price as current_price,
        extract(month from contract_month)::int as calendar_month
    from {{ ref('mkt_daily_settlements') }}
    where is_price_valid = true
)

select
    cs.commodity_symbol,
    cs.settlement_date,
    cs.contract_month,
    cs.current_price,
    hs.historical_avg_price,
    hs.historical_std,
    case
        when hs.historical_avg_price != 0
        then ((cs.current_price - hs.historical_avg_price) / hs.historical_avg_price * 100)
        else 0
    end as deviation_pct,
    case
        when hs.historical_std is not null and hs.historical_std > 0
        then (cs.current_price - hs.historical_avg_price) / hs.historical_std
        else 0
    end as z_score
from current_settlements cs
inner join historical_stats hs
    on cs.commodity_symbol = hs.commodity_symbol
    and cs.calendar_month = hs.calendar_month
