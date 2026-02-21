-- COT positioning analysis with contrarian signal detection.
-- Identifies extreme positioning and generates intelligence summaries
-- for each dairy commodity.

with latest as (
    select
        *,
        row_number() over (
            partition by cme_symbol
            order by report_date desc
        ) as rn
    from {{ ref('mkt_cot_positioning') }}
),

current_positioning as (
    select * from latest where rn = 1
)

select
    report_date,
    commodity,
    cme_symbol,
    open_interest,
    managed_money_net,
    managed_money_net_pctile,
    managed_money_net_change,
    managed_money_extreme_long,
    managed_money_extreme_short,
    producer_merchant_net,
    producer_merchant_net_pctile,
    producer_merchant_net_change,
    producer_merchant_extreme_long,
    producer_merchant_extreme_short,
    swap_dealer_net,
    other_reportable_net,
    -- Contrarian signal: managed money at one extreme, commercials at the other
    case
        when managed_money_extreme_long and producer_merchant_extreme_short
            then true
        when managed_money_extreme_short and producer_merchant_extreme_long
            then true
        else false
    end as contrarian_signal,
    -- Directional bias from contrarian signal
    case
        when managed_money_extreme_long and producer_merchant_extreme_short
            then 'bearish'
        when managed_money_extreme_short and producer_merchant_extreme_long
            then 'bullish'
        else 'neutral'
    end as directional_bias,
    -- Intelligence summary
    case
        when managed_money_extreme_long and producer_merchant_extreme_short
            then 'Managed money net long at '
                 || round(managed_money_net_pctile)
                 || 'th percentile while commercials are heavily short. '
                 || 'Historically precedes price correction.'
        when managed_money_extreme_short and producer_merchant_extreme_long
            then 'Managed money capitulation at '
                 || round(managed_money_net_pctile)
                 || 'th percentile. Commercials accumulating. '
                 || 'Historically precedes price recovery.'
        when managed_money_extreme_long
            then 'Managed money net long at '
                 || round(managed_money_net_pctile)
                 || 'th percentile. Crowded long positioning.'
        when managed_money_extreme_short
            then 'Managed money net short at '
                 || round(managed_money_net_pctile)
                 || 'th percentile. Speculative capitulation.'
        when producer_merchant_extreme_short
            then 'Commercials heavily short at '
                 || round(producer_merchant_net_pctile)
                 || 'th percentile. Aggressive hedging by producers.'
        when producer_merchant_extreme_long
            then 'Commercials accumulating at '
                 || round(producer_merchant_net_pctile)
                 || 'th percentile. Unusual long positioning by producers.'
        else 'Institutional positioning within normal range. No extreme signal.'
    end as intelligence_summary
from current_positioning
