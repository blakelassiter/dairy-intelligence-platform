-- Basis = Spot/Benchmark Price - Nearest Futures Settlement Price
-- Uses AMS DataMart reported dairy prices:
--   NDPSR weekly spot prices (butter, block cheese, barrel cheese, dry whey, NFDM)
--   FMMO monthly class prices (Class III, Class IV)
-- joined to front-month CME futures settlements.
-- Basis risk is a key challenge in dairy hedging: the spread between
-- the benchmark price and the futures price does not always converge
-- perfectly at settlement.

with ndpsr as (
    select
        cme_symbol,
        commodity_name,
        report_date,
        price_per_unit as spot_price,
        rolling_4period_avg
    from {{ ref('mkt_ndpsr_prices') }}
),

-- Get front-month futures price for each settlement date
-- Front month = contract_month closest to but >= settlement_date
front_month as (
    select
        commodity_symbol,
        settlement_date,
        contract_month as front_month_contract,
        settlement_price,
        row_number() over (
            partition by commodity_symbol, settlement_date
            order by contract_month asc
        ) as rn
    from {{ ref('mkt_daily_settlements') }}
    where contract_month >= settlement_date
      and is_price_valid = true
),

front as (
    select
        commodity_symbol,
        settlement_date,
        front_month_contract,
        settlement_price
    from front_month
    where rn = 1
),

-- For each report date, find the closest prior futures settlement
-- Match to the most recent futures settlement on or before that report date
matched as (
    select
        n.cme_symbol as commodity_symbol,
        n.report_date as settlement_date,
        f.front_month_contract,
        n.spot_price as spot_proxy_price,
        f.settlement_price as futures_price,
        n.spot_price - f.settlement_price as basis
    from ndpsr n
    inner join lateral (
        select
            front_month_contract,
            settlement_price
        from front
        where commodity_symbol = n.cme_symbol
          and settlement_date <= n.report_date
        order by settlement_date desc
        limit 1
    ) f on true
),

-- Rolling basis statistics over 12 periods
with_stats as (
    select
        commodity_symbol,
        settlement_date,
        front_month_contract,
        spot_proxy_price,
        basis,
        avg(basis) over (
            partition by commodity_symbol
            order by settlement_date
            rows between 11 preceding and current row
        ) as basis_30d_avg,
        stddev(basis) over (
            partition by commodity_symbol
            order by settlement_date
            rows between 11 preceding and current row
        ) as basis_30d_std
    from matched
)

select
    commodity_symbol,
    settlement_date,
    front_month_contract,
    spot_proxy_price,
    basis,
    basis_30d_avg,
    basis_30d_std
from with_stats
