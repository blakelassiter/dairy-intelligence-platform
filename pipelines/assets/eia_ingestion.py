"""Dagster asset for EIA energy data ingestion.

Fetches WTI Crude Oil and Henry Hub Natural Gas spot prices from the
EIA API v2 and writes raw data to staging.raw_eia_energy as JSONB.
"""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta

import structlog
from dagster import AssetExecutionContext, Output, asset

from pipelines.resources import DatabaseResource, EIASourceResource
from src.models.sqlalchemy.staging import RawEIAEnergy

logger = structlog.get_logger(__name__)

ENERGY_SYMBOLS = ["CL", "NG"]
SEED_START = date(2024, 8, 1)
SEED_END = date(2026, 2, 18)


@asset(
    group_name="ingestion",
    description="Ingest EIA energy data into staging",
)
def ingest_eia_energy(
    context: AssetExecutionContext,
    eia_source: EIASourceResource,
    database: DatabaseResource,
) -> Output[None]:
    """Fetch EIA energy price data and write to staging."""
    source = eia_source.get_source()
    session = database.get_session()
    total_count = 0

    # Dynamic date range: live fetches last 730 days
    if eia_source.data_source_mode == "live":
        eia_end = date.today()
        eia_start = eia_end - timedelta(days=730)
    else:
        eia_start = SEED_START
        eia_end = SEED_END

    try:
        for symbol in ENERGY_SYMBOLS:
            observations = asyncio.get_event_loop().run_until_complete(
                source.fetch_energy_prices(symbol, eia_start, eia_end)
            )

            for obs in observations:
                raw_data = {
                    "series_id": obs.series_id,
                    "period": obs.period.isoformat(),
                    "value": str(obs.value) if obs.value is not None else None,
                    "unit": obs.unit,
                }
                row = RawEIAEnergy(
                    id=uuid.uuid4(),
                    source="seed" if eia_source.data_source_mode == "seed" else "eia",
                    raw_data=raw_data,
                )
                session.add(row)

            total_count += len(observations)
            context.log.info(f"Ingested {len(observations)} EIA observations for {symbol}")

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    context.log.info(f"Total EIA observations ingested: {total_count}")
    return Output(
        None,
        metadata={
            "record_count": total_count,
            "source": eia_source.data_source_mode,
            "timestamp": datetime.now(UTC).isoformat(),
            "symbols": ENERGY_SYMBOLS,
        },
    )
