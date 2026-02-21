-- Verify all correlations have a minimum sample size of 6

select *
from {{ ref('cross_market_correlations') }}
where sample_size < 6
