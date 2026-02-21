-- Milk crush margin: value of processing milk into cheese and whey minus milk cost
-- Formula: Crush Margin = (P_cheese * Y_cheese + P_whey * Y_whey) - P_milk
-- Where:
--   P_milk = Class III Milk futures (DC) in $/cwt
--   P_cheese = Cash-Settled Cheese futures (CSC) in $/lb
--   P_whey = Dry Whey futures (DY) in $/lb
--   Y_cheese = 10.0 lbs cheese per cwt milk (USDA standard yield)
--   Y_whey = 5.8 lbs dry whey per cwt milk (USDA standard yield)

with milk as (
    select
        settlement_date,
        contract_month,
        settlement_price as milk_price_cwt
    from {{ ref('mkt_daily_settlements') }}
    where commodity_symbol = 'DC'
      and is_price_valid = true
),

cheese as (
    select
        settlement_date,
        contract_month,
        settlement_price as cheese_price_lb
    from {{ ref('mkt_daily_settlements') }}
    where commodity_symbol = 'CSC'
      and is_price_valid = true
),

whey as (
    select
        settlement_date,
        contract_month,
        settlement_price as whey_price_lb
    from {{ ref('mkt_daily_settlements') }}
    where commodity_symbol = 'DY'
      and is_price_valid = true
)

select
    m.settlement_date,
    m.contract_month,
    (c.cheese_price_lb * 10.0 + w.whey_price_lb * 5.8) - m.milk_price_cwt as crush_margin,
    m.milk_price_cwt,
    c.cheese_price_lb,
    w.whey_price_lb,
    10.0::decimal(4,1) as cheese_yield,
    5.8::decimal(4,1) as whey_yield
from milk m
inner join cheese c
    on m.settlement_date = c.settlement_date
    and m.contract_month = c.contract_month
inner join whey w
    on m.settlement_date = w.settlement_date
    and m.contract_month = w.contract_month
