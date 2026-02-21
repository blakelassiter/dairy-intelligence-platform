-- Verify the crush margin formula:
-- margin = (cheese_price_lb * cheese_yield + whey_price_lb * whey_yield) - milk_price_cwt
-- Allow 0.01 rounding tolerance

select *
from {{ ref('crush_margins') }}
where abs(
    crush_margin - (cheese_price_lb * cheese_yield + whey_price_lb * whey_yield - milk_price_cwt)
) > 0.01
