-- Feed cost prices from FRED: corn, soybeans and soybean meal
-- Dollar-denominated IMF series with bushel/short ton conversions
-- Conversion factors:
--   Corn: 1 metric ton = 25.4 bushels
--   Soybeans: 1 metric ton = 36.7 bushels
--   Soybean meal: 1 metric ton = 1.1023 short tons

with feed_data as (
    select * from {{ ref('stg_fred_rates') }}
    where series_id in ('PMAIZMTUSDM', 'PSOYBUSDM', 'PSMEAUSDM')
      and value is not null
),

corn as (
    select
        observation_date,
        'corn' as commodity,
        series_id,
        value as price_per_metric_ton,
        (value / 25.4)::decimal(12,4) as approx_price_per_bushel,
        cast(null as decimal(12,4)) as approx_price_per_short_ton,
        lag(value) over (order by observation_date) as prev_month_value,
        case
            when lag(value) over (order by observation_date) is not null
                and lag(value) over (order by observation_date) != 0
            then ((value - lag(value) over (order by observation_date))
                  / lag(value) over (order by observation_date) * 100)::decimal(8,2)
            else null
        end as mom_change_pct
    from feed_data
    where series_id = 'PMAIZMTUSDM'
),

soybeans as (
    select
        observation_date,
        'soybeans' as commodity,
        series_id,
        value as price_per_metric_ton,
        (value / 36.7)::decimal(12,4) as approx_price_per_bushel,
        cast(null as decimal(12,4)) as approx_price_per_short_ton,
        lag(value) over (order by observation_date) as prev_month_value,
        case
            when lag(value) over (order by observation_date) is not null
                and lag(value) over (order by observation_date) != 0
            then ((value - lag(value) over (order by observation_date))
                  / lag(value) over (order by observation_date) * 100)::decimal(8,2)
            else null
        end as mom_change_pct
    from feed_data
    where series_id = 'PSOYBUSDM'
),

soybean_meal as (
    select
        observation_date,
        'soybean_meal' as commodity,
        series_id,
        value as price_per_metric_ton,
        cast(null as decimal(12,4)) as approx_price_per_bushel,
        (value / 1.1023)::decimal(12,4) as approx_price_per_short_ton,
        lag(value) over (order by observation_date) as prev_month_value,
        case
            when lag(value) over (order by observation_date) is not null
                and lag(value) over (order by observation_date) != 0
            then ((value - lag(value) over (order by observation_date))
                  / lag(value) over (order by observation_date) * 100)::decimal(8,2)
            else null
        end as mom_change_pct
    from feed_data
    where series_id = 'PSMEAUSDM'
)

select * from corn
union all
select * from soybeans
union all
select * from soybean_meal
