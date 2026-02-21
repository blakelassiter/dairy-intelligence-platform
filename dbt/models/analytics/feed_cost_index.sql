-- Composite feed cost index for dairy operations
-- Approximates monthly feed cost per cow using corn and soybean meal prices
-- A dairy cow eats roughly 55 lbs corn + 8 lbs soybean meal per day
-- Monthly: ~1,650 lbs corn (~29.5 bushels) + ~240 lbs soybean meal (~0.12 short tons)

with monthly_costs as (
    select
        c.observation_date,
        c.approx_price_per_bushel as corn_per_bushel,
        sm.approx_price_per_short_ton as meal_per_short_ton,
        (c.approx_price_per_bushel * 29.5
         + sm.approx_price_per_short_ton * 0.12)::decimal(12,2) as monthly_feed_cost_per_cow
    from {{ ref('mkt_feed_costs') }} c
    inner join {{ ref('mkt_feed_costs') }} sm
        on c.observation_date = sm.observation_date
        and sm.commodity = 'soybean_meal'
    where c.commodity = 'corn'
)

select
    observation_date,
    corn_per_bushel,
    meal_per_short_ton,
    monthly_feed_cost_per_cow,
    lag(monthly_feed_cost_per_cow, 1) over (
        order by observation_date
    ) as prev_month_cost,
    lag(monthly_feed_cost_per_cow, 12) over (
        order by observation_date
    ) as prev_year_cost,
    case
        when lag(monthly_feed_cost_per_cow, 1) over (order by observation_date) is not null
            and lag(monthly_feed_cost_per_cow, 1) over (order by observation_date) != 0
        then ((monthly_feed_cost_per_cow
               - lag(monthly_feed_cost_per_cow, 1) over (order by observation_date))
              / lag(monthly_feed_cost_per_cow, 1) over (order by observation_date)
              * 100)::decimal(8,2)
        else null
    end as mom_change_pct,
    case
        when lag(monthly_feed_cost_per_cow, 12) over (order by observation_date) is not null
            and lag(monthly_feed_cost_per_cow, 12) over (order by observation_date) != 0
        then ((monthly_feed_cost_per_cow
               - lag(monthly_feed_cost_per_cow, 12) over (order by observation_date))
              / lag(monthly_feed_cost_per_cow, 12) over (order by observation_date)
              * 100)::decimal(8,2)
        else null
    end as yoy_change_pct,
    avg(monthly_feed_cost_per_cow) over (
        order by observation_date
        rows between 12 preceding and 1 preceding
    )::decimal(12,2) as trailing_12mo_avg,
    case
        when avg(monthly_feed_cost_per_cow) over (
                 order by observation_date
                 rows between 12 preceding and 1 preceding
             ) is not null
            and monthly_feed_cost_per_cow > 1.1 * avg(monthly_feed_cost_per_cow) over (
                 order by observation_date
                 rows between 12 preceding and 1 preceding
             )
        then 'elevated'
        when avg(monthly_feed_cost_per_cow) over (
                 order by observation_date
                 rows between 12 preceding and 1 preceding
             ) is not null
            and monthly_feed_cost_per_cow < 0.9 * avg(monthly_feed_cost_per_cow) over (
                 order by observation_date
                 rows between 12 preceding and 1 preceding
             )
        then 'depressed'
        else 'normal'
    end as cost_regime
from monthly_costs
