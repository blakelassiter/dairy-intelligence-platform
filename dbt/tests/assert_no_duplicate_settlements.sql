-- No duplicate settlements for same commodity + date + contract_month
select
    commodity_symbol,
    settlement_date,
    contract_month,
    count(*) as row_count
from {{ ref('mkt_daily_settlements') }}
group by commodity_symbol, settlement_date, contract_month
having count(*) > 1
