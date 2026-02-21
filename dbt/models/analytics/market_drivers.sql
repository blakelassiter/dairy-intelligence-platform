-- Market driver intelligence from cross-market correlations and COT positioning.
-- Joins optimal-lag correlations with latest indicator values to produce
-- directional bias and plain-English intelligence summaries.

with optimal_correlations as (
    -- Pick the single optimal lag per relationship (break ties by highest abs(correlation))
    select
        relationship,
        lag_offset as lead_months,
        correlation,
        sample_size,
        row_number() over (
            partition by relationship
            order by abs(correlation) desc, lag_offset asc
        ) as rn
    from {{ ref('cross_market_correlations') }}
    where is_optimal_lag = true
),

best_correlations as (
    select
        relationship,
        lead_months,
        correlation,
        sample_size
    from optimal_correlations
    where rn = 1
),

-- Latest feed cost index values
latest_feed_cost as (
    select
        observation_date,
        corn_per_bushel,
        meal_per_short_ton,
        monthly_feed_cost_per_cow,
        mom_change_pct as feed_mom_change_pct
    from {{ ref('feed_cost_index') }}
    order by observation_date desc
    limit 1
),

-- Latest cold storage MoM% for cheese and butter
latest_cheese_inventory as (
    select
        report_date,
        mom_change_pct
    from {{ ref('cold_storage_analysis') }}
    where commodity_desc = 'CHEESE'
      and mom_change_pct is not null
    order by report_date desc
    limit 1
),

latest_butter_inventory as (
    select
        report_date,
        mom_change_pct
    from {{ ref('cold_storage_analysis') }}
    where commodity_desc = 'BUTTER'
      and mom_change_pct is not null
    order by report_date desc
    limit 1
),

-- Latest NDPSR cheese spot PoP%
latest_ndpsr_cheese as (
    select
        report_date,
        pop_change_pct
    from {{ ref('mkt_ndpsr_prices') }}
    where cme_symbol = 'CSC'
      and pop_change_pct is not null
    order by report_date desc
    limit 1
),

-- Build current indicator values per relationship
all_current as (
    select
        'corn_price_vs_class_iii' as relationship,
        'DC' as affected_instrument,
        coalesce(lf.feed_mom_change_pct, 0)::numeric as indicator_trend_pct
    from latest_feed_cost lf

    union all

    select
        'soybean_meal_vs_class_iii' as relationship,
        'DC' as affected_instrument,
        coalesce(lf.feed_mom_change_pct, 0)::numeric as indicator_trend_pct
    from latest_feed_cost lf

    union all

    select
        'feed_cost_index_vs_class_iii' as relationship,
        'DC' as affected_instrument,
        coalesce(lf.feed_mom_change_pct, 0)::numeric as indicator_trend_pct
    from latest_feed_cost lf

    union all

    select
        'cheese_inventory_vs_cheese_futures' as relationship,
        'CSC' as affected_instrument,
        coalesce(lci.mom_change_pct, 0)::numeric as indicator_trend_pct
    from latest_cheese_inventory lci

    union all

    select
        'butter_inventory_vs_butter_futures' as relationship,
        'CB' as affected_instrument,
        coalesce(lbi.mom_change_pct, 0)::numeric as indicator_trend_pct
    from latest_butter_inventory lbi

    union all

    select
        'ndpsr_cheese_spot_vs_cheese_futures' as relationship,
        'CSC' as affected_instrument,
        coalesce(ln.pop_change_pct, 0)::numeric as indicator_trend_pct
    from latest_ndpsr_cheese ln
),

-- Join correlations to current indicator state
correlation_drivers as (
    select
        -- Human-readable driver name
        case bc.relationship
            when 'corn_price_vs_class_iii' then 'Corn Price'
            when 'soybean_meal_vs_class_iii' then 'Soybean Meal Price'
            when 'feed_cost_index_vs_class_iii' then 'Feed Cost Index'
            when 'cheese_inventory_vs_cheese_futures' then 'Cheese Inventory'
            when 'butter_inventory_vs_butter_futures' then 'Butter Inventory'
            when 'ndpsr_cheese_spot_vs_cheese_futures' then 'NDPSR Cheese Spot'
            else bc.relationship
        end as driver,
        ac.affected_instrument,
        bc.lead_months,
        bc.correlation,
        bc.sample_size,
        ac.indicator_trend_pct,
        -- Directional bias: sign of (correlation * trend) determines direction
        case
            when abs(bc.correlation) < 0.3 then 'neutral'
            when bc.sample_size < 6 then 'neutral'
            when abs(ac.indicator_trend_pct) < 0.5 then 'neutral'
            when bc.correlation * ac.indicator_trend_pct > 0 then 'bullish'
            when bc.correlation * ac.indicator_trend_pct < 0 then 'bearish'
            else 'neutral'
        end as directional_bias,
        -- Intelligence summary template
        case bc.relationship
            when 'corn_price_vs_class_iii' then 'Corn Price'
            when 'soybean_meal_vs_class_iii' then 'Soybean Meal Price'
            when 'feed_cost_index_vs_class_iii' then 'Feed Cost Index'
            when 'cheese_inventory_vs_cheese_futures' then 'Cheese Inventory'
            when 'butter_inventory_vs_butter_futures' then 'Butter Inventory'
            when 'ndpsr_cheese_spot_vs_cheese_futures' then 'NDPSR Cheese Spot'
            else bc.relationship
        end
        || ' shows a '
        || case
            when abs(bc.correlation) >= 0.7 then 'strong'
            when abs(bc.correlation) >= 0.4 then 'moderate'
            else 'weak'
        end
        || ' '
        || case
            when bc.correlation >= 0 then 'positive'
            else 'negative'
        end
        || ' correlation (r=' || round(bc.correlation::numeric, 2)
        || ') with ' || ac.affected_instrument
        || ' at ' || bc.lead_months || '-month lead. '
        || 'Currently '
        || case
            when ac.indicator_trend_pct > 0.5 then 'rising'
            when ac.indicator_trend_pct < -0.5 then 'falling'
            else 'stable'
        end
        || ' (' || round(ac.indicator_trend_pct::numeric, 1) || '% MoM), '
        || 'implying '
        || case
            when abs(bc.correlation) < 0.3 then 'no clear directional signal'
            when abs(ac.indicator_trend_pct) < 0.5 then 'no clear directional signal'
            when bc.correlation * ac.indicator_trend_pct > 0 then 'upward pressure on ' || ac.affected_instrument
            when bc.correlation * ac.indicator_trend_pct < 0 then 'downward pressure on ' || ac.affected_instrument
            else 'no clear directional signal'
        end
        || '.'
        as intelligence_summary
    from best_correlations bc
    inner join all_current ac
        on bc.relationship = ac.relationship
),

-- COT positioning as a market driver (concurrent, no lead)
cot_drivers as (
    select
        'COT Positioning' as driver,
        cme_symbol as affected_instrument,
        0 as lead_months,
        case
            when managed_money_extreme_long and producer_merchant_extreme_short
                then -0.5
            when managed_money_extreme_short and producer_merchant_extreme_long
                then 0.5
            else 0.0
        end::numeric as correlation,
        1 as sample_size,
        managed_money_net_pctile::numeric as indicator_trend_pct,
        directional_bias,
        intelligence_summary
    from {{ ref('cot_analysis') }}
)

select
    driver,
    affected_instrument,
    lead_months,
    correlation,
    sample_size,
    indicator_trend_pct,
    directional_bias,
    intelligence_summary
from correlation_drivers

union all

select
    driver,
    affected_instrument,
    lead_months,
    correlation,
    sample_size,
    indicator_trend_pct,
    directional_bias,
    intelligence_summary
from cot_drivers
