"""Dagster sensors for data freshness monitoring.

Check staging table max(ingested_at) against expected update frequency.
"""

from datetime import UTC, datetime, timedelta

import structlog
from dagster import SensorEvaluationContext, SensorResult, sensor
from sqlalchemy import func, select

from pipelines.resources import DatabaseResource
from src.models.sqlalchemy.staging import RawCMESettlement, RawUSDADairy

logger = structlog.get_logger(__name__)

# Staleness thresholds
CME_STALE_HOURS = 26  # Should update daily
USDA_STALE_DAYS = 8  # Should update weekly


@sensor(minimum_interval_seconds=3600)
def data_freshness_sensor(
    context: SensorEvaluationContext,
    database: DatabaseResource,
) -> SensorResult:
    """Check staging data freshness and log warnings if stale."""
    session = database.get_session()
    now = datetime.now(UTC)

    try:
        # Check CME freshness
        cme_result = session.execute(select(func.max(RawCMESettlement.ingested_at))).scalar()

        if cme_result is not None:
            cme_age = now - cme_result.replace(tzinfo=UTC)
            if cme_age > timedelta(hours=CME_STALE_HOURS):
                context.log.warning(
                    f"CME data is stale: last ingested "
                    f"{cme_age.total_seconds() / 3600:.1f} hours ago"
                )

        # Check USDA freshness
        usda_result = session.execute(select(func.max(RawUSDADairy.ingested_at))).scalar()

        if usda_result is not None:
            usda_age = now - usda_result.replace(tzinfo=UTC)
            if usda_age > timedelta(days=USDA_STALE_DAYS):
                context.log.warning(f"USDA data is stale: last ingested {usda_age.days} days ago")

    finally:
        session.close()

    return SensorResult(run_requests=[])
