-- All settlement prices should be positive
select *
from {{ ref('mkt_daily_settlements') }}
where settlement_price <= 0
