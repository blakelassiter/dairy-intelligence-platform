-- Verify curve points are in chronological order within each curve.
-- No curve_date should be <= the previous curve_date for the same
-- commodity and as_of_date.
-- The forward_curves table is created by Dagster, not dbt, so this
-- test is skipped when the table does not yet exist.

{% set table_exists_query %}
    select exists (
        select 1 from information_schema.tables
        where table_schema = 'analytics' and table_name = 'forward_curves'
    )
{% endset %}

{% set results = run_query(table_exists_query) %}
{% if results and results.rows[0][0] %}

with ordered as (
    select
        commodity_symbol,
        as_of_date,
        curve_date,
        lag(curve_date) over (
            partition by commodity_symbol, as_of_date
            order by curve_date
        ) as prev_date
    from analytics.forward_curves
)

select *
from ordered
where prev_date is not null and curve_date <= prev_date

{% else %}

-- Table does not exist yet; return zero rows so the test passes
select 1 as dummy where false

{% endif %}
