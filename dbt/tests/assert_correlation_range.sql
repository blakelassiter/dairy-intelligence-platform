-- Verify all correlation values are between -1 and 1

select *
from {{ ref('cross_market_correlations') }}
where correlation < -1
   or correlation > 1
