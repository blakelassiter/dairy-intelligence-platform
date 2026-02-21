-- Cold storage inventory analysis for dairy commodities
-- Calculates month-over-month, year-over-year changes, seasonal averages
-- and inventory trend (building, drawing, stable)
--
-- Key insight: inventory direction is a leading indicator for dairy prices.
-- Rising cheese inventory precedes price drops. Falling inventory precedes rallies.
-- Where cold storage trend plugs into trade signals:
--   inventory drawing = bullish (BUY lean)
--   inventory building = bearish (SELL lean)
--   stable = neutral

-- Filter to top-level totals per commodity to avoid double-counting sub-categories.
-- NASS returns sub-types (e.g. WHEY DRY, WHEY LACTOSE, WHEY PROTEIN CONCENTRATE)
-- alongside aggregate totals. We pick one representative row per commodity.
with filtered as (
    select
        commodity_desc,
        short_desc,
        report_date,
        stocks_lbs
    from {{ ref('stg_usda_cold_storage') }}
    where report_date is not null
      and (
          -- Live NASS data has detailed short_desc values
          short_desc in (
              'BUTTER, COLD STORAGE - STOCKS, MEASURED IN LB',
              'BUTTERMILK, DRY - STOCKS, MEASURED IN LB',
              'CHEESE, NATURAL, COLD STORAGE, CHILLED - STOCKS, MEASURED IN LB',
              'MILK, DRY, NONFAT, HUMAN - STOCKS, MEASURED IN LB',
              'WHEY, DRY - STOCKS, MEASURED IN LB'
          )
          -- Seed data uses commodity_desc with empty short_desc
          or (coalesce(short_desc, '') = ''
              and commodity_desc in ('BUTTER', 'BUTTERMILK', 'CHEESE', 'MILK', 'WHEY'))
      )
),

base as (
    select
        commodity_desc,
        report_date,
        stocks_lbs,
        extract(month from report_date)::integer as calendar_month,
        extract(year from report_date)::integer as report_year
    from filtered
),

with_changes as (
    select
        commodity_desc,
        report_date,
        stocks_lbs,
        calendar_month,
        report_year,

        -- Month-over-month
        lag(stocks_lbs, 1) over (
            partition by commodity_desc order by report_date
        ) as prev_month_stocks,

        -- Year-over-year (12 months back)
        lag(stocks_lbs, 12) over (
            partition by commodity_desc order by report_date
        ) as prev_year_stocks,

        -- Consecutive direction tracking: compare to previous 3 months
        lag(stocks_lbs, 1) over (
            partition by commodity_desc order by report_date
        ) as lag_1,
        lag(stocks_lbs, 2) over (
            partition by commodity_desc order by report_date
        ) as lag_2,
        lag(stocks_lbs, 3) over (
            partition by commodity_desc order by report_date
        ) as lag_3
    from base
),

seasonal_avg as (
    select
        commodity_desc,
        calendar_month,
        avg(stocks_lbs)::numeric as avg_stocks,
        count(*) as sample_count
    from base
    group by commodity_desc, calendar_month
),

analysis as (
    select
        wc.commodity_desc,
        wc.report_date,
        wc.stocks_lbs,
        wc.calendar_month,

        -- Month-over-month change
        wc.stocks_lbs - wc.prev_month_stocks as mom_change_lbs,
        case
            when wc.prev_month_stocks is not null and wc.prev_month_stocks != 0
            then ((wc.stocks_lbs - wc.prev_month_stocks)::numeric
                  / wc.prev_month_stocks * 100)::decimal(8,2)
            else null
        end as mom_change_pct,

        -- Year-over-year change
        wc.stocks_lbs - wc.prev_year_stocks as yoy_change_lbs,
        case
            when wc.prev_year_stocks is not null and wc.prev_year_stocks != 0
            then ((wc.stocks_lbs - wc.prev_year_stocks)::numeric
                  / wc.prev_year_stocks * 100)::decimal(8,2)
            else null
        end as yoy_change_pct,

        -- Seasonal comparison
        sa.avg_stocks as seasonal_avg_stocks,
        case
            when sa.avg_stocks is not null and sa.avg_stocks != 0
            then ((wc.stocks_lbs - sa.avg_stocks)
                  / sa.avg_stocks * 100)::decimal(8,2)
            else null
        end as vs_seasonal_avg_pct,

        -- Trend detection: 3+ consecutive months in same direction
        case
            when wc.lag_1 is not null
                and wc.lag_2 is not null
                and wc.lag_3 is not null
                and wc.stocks_lbs > wc.lag_1
                and wc.lag_1 > wc.lag_2
                and wc.lag_2 > wc.lag_3
            then 'building'
            when wc.lag_1 is not null
                and wc.lag_2 is not null
                and wc.lag_3 is not null
                and wc.stocks_lbs < wc.lag_1
                and wc.lag_1 < wc.lag_2
                and wc.lag_2 < wc.lag_3
            then 'drawing'
            else 'stable'
        end as trend
    from with_changes wc
    left join seasonal_avg sa
        on wc.commodity_desc = sa.commodity_desc
        and wc.calendar_month = sa.calendar_month
)

select * from analysis
