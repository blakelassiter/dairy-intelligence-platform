"""Dagster schedules for data ingestion.

Schedules are defined but not activated by default in seed mode.
In production, these would run automatically.
"""

from dagster import AssetSelection, DefaultScheduleStatus, ScheduleDefinition

# Daily: CME settlements + FRED rates + all downstream dbt models
# Runs at 1am CT (07:00 UTC) Mon-Fri after CME midnight publication
daily_settlement_schedule = ScheduleDefinition(
    name="daily_settlement_schedule",
    target=(
        AssetSelection.assets("ingest_cme_settlements") | AssetSelection.assets("ingest_fred_rates")
    ).downstream(),
    cron_schedule="0 7 * * 1-5",  # 1am CT = 7am UTC
    default_status=DefaultScheduleStatus.STOPPED,
)

# Weekly: USDA NDPSR dairy data
# Runs Wednesday afternoons (NDPSR publishes Wednesday)
weekly_usda_schedule = ScheduleDefinition(
    name="weekly_usda_schedule",
    target=AssetSelection.assets("ingest_usda_dairy"),
    cron_schedule="0 20 * * 3",  # 2pm CT = 8pm UTC on Wednesdays
    default_status=DefaultScheduleStatus.STOPPED,
)

# Monthly: USDA production reports
# Runs around the 20th of each month
monthly_usda_schedule = ScheduleDefinition(
    name="monthly_usda_schedule",
    target=AssetSelection.assets("ingest_usda_dairy"),
    cron_schedule="0 22 20 * *",  # 4pm CT = 10pm UTC on the 20th
    default_status=DefaultScheduleStatus.STOPPED,
)
