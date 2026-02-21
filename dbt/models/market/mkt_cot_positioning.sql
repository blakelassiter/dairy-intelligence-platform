-- COT positioning metrics with net positions, percentiles and extreme flags.
-- Calculates derived metrics for each commodity and report date from
-- the disaggregated CFTC Commitments of Traders report.

with base as (
    select
        report_date,
        commodity,
        cme_symbol,
        open_interest,
        producer_merchant_long,
        producer_merchant_short,
        swap_dealer_long,
        swap_dealer_short,
        managed_money_long,
        managed_money_short,
        other_reportable_long,
        other_reportable_short,
        nonreportable_long,
        nonreportable_short,
        -- Net positions by category
        producer_merchant_long - producer_merchant_short as producer_merchant_net,
        managed_money_long - managed_money_short as managed_money_net,
        swap_dealer_long - swap_dealer_short as swap_dealer_net,
        other_reportable_long - other_reportable_short as other_reportable_net,
        nonreportable_long - nonreportable_short as nonreportable_net
    from {{ ref('stg_cftc_cot') }}
    where open_interest > 0
),

with_pct as (
    select
        *,
        -- Positioning as percent of open interest
        case
            when open_interest > 0
            then (managed_money_long - managed_money_short)::numeric / open_interest * 100
            else 0
        end as managed_money_net_pct,
        case
            when open_interest > 0
            then (producer_merchant_long - producer_merchant_short)::numeric / open_interest * 100
            else 0
        end as producer_merchant_net_pct
    from base
),

with_percentiles as (
    select
        *,
        -- Rolling 52-week historical percentile
        percent_rank() over (
            partition by cme_symbol
            order by managed_money_net
        ) * 100 as managed_money_net_pctile,
        percent_rank() over (
            partition by cme_symbol
            order by producer_merchant_net
        ) * 100 as producer_merchant_net_pctile,
        -- Week-over-week position change
        managed_money_net - lag(managed_money_net) over (
            partition by cme_symbol order by report_date
        ) as managed_money_net_change,
        producer_merchant_net - lag(producer_merchant_net) over (
            partition by cme_symbol order by report_date
        ) as producer_merchant_net_change
    from with_pct
)

select
    report_date,
    commodity,
    cme_symbol,
    open_interest,
    producer_merchant_long,
    producer_merchant_short,
    producer_merchant_net,
    swap_dealer_long,
    swap_dealer_short,
    swap_dealer_net,
    managed_money_long,
    managed_money_short,
    managed_money_net,
    other_reportable_long,
    other_reportable_short,
    other_reportable_net,
    nonreportable_long,
    nonreportable_short,
    nonreportable_net,
    round(managed_money_net_pct::numeric, 2) as managed_money_net_pct,
    round(producer_merchant_net_pct::numeric, 2) as producer_merchant_net_pct,
    round(managed_money_net_pctile::numeric, 2) as managed_money_net_pctile,
    round(producer_merchant_net_pctile::numeric, 2) as producer_merchant_net_pctile,
    managed_money_net_change,
    producer_merchant_net_change,
    -- Extreme positioning flags (90th/10th percentile thresholds)
    managed_money_net_pctile > 90 as managed_money_extreme_long,
    managed_money_net_pctile < 10 as managed_money_extreme_short,
    producer_merchant_net_pctile > 90 as producer_merchant_extreme_long,
    producer_merchant_net_pctile < 10 as producer_merchant_extreme_short
from with_percentiles
