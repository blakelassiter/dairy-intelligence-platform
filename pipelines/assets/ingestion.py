"""Dagster ingestion assets that fetch data and write to staging tables.

Each asset:
1. Fetches data via a source adapter (seed or live, depending on config)
2. Writes raw data as JSONB rows to the appropriate staging table
3. Logs record counts and returns metadata
"""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta

import structlog
from dagster import AssetExecutionContext, Output, asset
from dateutil.relativedelta import relativedelta

from pipelines.resources import (
    AMSSourceResource,
    CFTCSourceResource,
    DatabaseResource,
    FREDSourceResource,
    SettlementSourceResource,
    USDASourceResource,
)
from src.models.sqlalchemy.staging import (
    RawCFTCCot,
    RawCMESettlement,
    RawFREDRates,
    RawUSDAColdStorage,
    RawUSDADairy,
    RawUSDANdpsr,
)

logger = structlog.get_logger(__name__)

# All 7 dairy commodity symbols
DAIRY_SYMBOLS = ["DC", "GDK", "CSC", "BLK", "CB", "GNF", "DY"]

# FRED series to ingest
FRED_TREASURY_SERIES = ["DGS3MO", "DGS1", "DGS2", "DGS5", "DGS10"]
FRED_FEED_COST_SERIES = ["PMAIZMTUSDM", "PSOYBUSDM", "PSMEAUSDM", "WPU012202", "WPU01830131"]
FRED_SERIES = FRED_TREASURY_SERIES + FRED_FEED_COST_SERIES

# Date range for seed data (Aug 2024 through Feb 2026)
SEED_START = date(2024, 8, 1)
SEED_END = date(2026, 2, 18)


@asset(
    group_name="ingestion",
    description="Ingest CME settlement data into staging",
)
def ingest_cme_settlements(
    context: AssetExecutionContext,
    settlement_source: SettlementSourceResource,
    database: DatabaseResource,
) -> Output[None]:
    """Fetch settlement data for all dairy instruments and write to staging.

    In live mode, fetches real settlement prices from Yahoo Finance covering
    24 months back and 18 months forward. In seed mode, reads from CSV files.
    """
    source = settlement_source.get_source()
    session = database.get_session()
    total_count = 0

    # Dynamic date range for live mode; fixed range for seed
    if settlement_source.data_source_mode == "live":
        today = date.today()
        cme_start = today - relativedelta(months=24)
        cme_end = today
    else:
        cme_start = SEED_START
        cme_end = SEED_END

    source_label = "seed" if settlement_source.data_source_mode == "seed" else "yfinance"

    try:
        for symbol in DAIRY_SYMBOLS:
            context.log.info(f"Fetching settlements for {symbol} ({source_label})...")
            settlements = asyncio.get_event_loop().run_until_complete(
                source.fetch_settlements(symbol, cme_start, cme_end)
            )

            for settlement in settlements:
                # Store as JSONB - use model field names as keys
                # The dbt model extracts using these exact key names
                raw_data = {
                    "commodity_symbol": settlement.commodity_symbol,
                    "contract_month": settlement.contract_month.isoformat(),
                    "settlement_date": settlement.settlement_date.isoformat(),
                    "settlement_price": str(settlement.price),
                    "volume": settlement.volume,
                    "open_interest": settlement.open_interest,
                }
                row = RawCMESettlement(
                    id=uuid.uuid4(),
                    source=source_label,
                    raw_data=raw_data,
                )
                session.add(row)

            total_count += len(settlements)
            context.log.info(f"Ingested {len(settlements)} settlements for {symbol}")

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    context.log.info(f"Total CME settlements ingested: {total_count}")
    return Output(
        None,
        metadata={
            "record_count": total_count,
            "source": source_label,
            "timestamp": datetime.now(UTC).isoformat(),
            "symbols": DAIRY_SYMBOLS,
        },
    )


@asset(
    group_name="ingestion",
    description="Ingest USDA dairy data into staging",
)
def ingest_usda_dairy(
    context: AssetExecutionContext,
    usda_source: USDASourceResource,
    database: DatabaseResource,
) -> Output[None]:
    """Fetch USDA dairy production and price data and write to staging."""
    source = usda_source.get_source()
    session = database.get_session()
    total_count = 0

    # Dynamic year range: live fetches current_year-1 to current_year
    if usda_source.data_source_mode == "live":
        usda_end_year = date.today().year
        usda_start_year = usda_end_year - 1
    else:
        usda_start_year = 2024
        usda_end_year = 2026

    try:
        # Fetch production data
        production_records = asyncio.get_event_loop().run_until_complete(
            source.fetch_dairy_production(usda_start_year, usda_end_year)
        )
        for record in production_records:
            raw_data = record.model_dump(mode="json")
            row = RawUSDADairy(
                id=uuid.uuid4(),
                source="seed" if usda_source.data_source_mode == "seed" else "usda_nass",
                raw_data=raw_data,
            )
            session.add(row)
        total_count += len(production_records)
        context.log.info(f"Ingested {len(production_records)} USDA production records")

        # Fetch price data
        price_records = asyncio.get_event_loop().run_until_complete(
            source.fetch_dairy_prices(usda_start_year, usda_end_year)
        )
        for record in price_records:
            raw_data = record.model_dump(mode="json")
            row = RawUSDADairy(
                id=uuid.uuid4(),
                source="seed" if usda_source.data_source_mode == "seed" else "usda_nass",
                raw_data=raw_data,
            )
            session.add(row)
        total_count += len(price_records)
        context.log.info(f"Ingested {len(price_records)} USDA price records")

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    context.log.info(f"Total USDA records ingested: {total_count}")
    return Output(
        None,
        metadata={
            "record_count": total_count,
            "source": usda_source.data_source_mode,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )


@asset(
    group_name="ingestion",
    description="Ingest FRED treasury rate data into staging",
)
def ingest_fred_rates(
    context: AssetExecutionContext,
    fred_source: FREDSourceResource,
    database: DatabaseResource,
) -> Output[None]:
    """Fetch FRED treasury rates and write to staging."""
    source = fred_source.get_source()
    session = database.get_session()
    total_count = 0

    # Dynamic date range: live fetches last 730 days
    if fred_source.data_source_mode == "live":
        fred_end = date.today()
        fred_start = fred_end - timedelta(days=730)
    else:
        fred_start = SEED_START
        fred_end = SEED_END

    try:
        for series_id in FRED_SERIES:
            observations = asyncio.get_event_loop().run_until_complete(
                source.fetch_series(series_id, fred_start, fred_end)
            )

            for obs in observations:
                raw_data = {
                    "series_id": obs.series_id,
                    "observation_date": obs.observation_date.isoformat(),
                    "value": str(obs.value) if obs.value is not None else None,
                }
                row = RawFREDRates(
                    id=uuid.uuid4(),
                    source="seed" if fred_source.data_source_mode == "seed" else "fred",
                    raw_data=raw_data,
                )
                session.add(row)

            total_count += len(observations)
            context.log.info(f"Ingested {len(observations)} FRED observations for {series_id}")

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    context.log.info(f"Total FRED observations ingested: {total_count}")
    return Output(
        None,
        metadata={
            "record_count": total_count,
            "source": fred_source.data_source_mode,
            "timestamp": datetime.now(UTC).isoformat(),
            "series": FRED_SERIES,
        },
    )


@asset(
    group_name="ingestion",
    description="Ingest USDA cold storage inventory data into staging",
)
def ingest_usda_cold_storage(
    context: AssetExecutionContext,
    usda_source: USDASourceResource,
    database: DatabaseResource,
) -> Output[None]:
    """Fetch USDA cold storage data for dairy commodities and write to staging."""
    source = usda_source.get_source()
    session = database.get_session()
    total_count = 0

    # Wider year range for cold storage: need history for YoY and seasonal averages
    if usda_source.data_source_mode == "live":
        usda_end_year = date.today().year
        usda_start_year = usda_end_year - 4
    else:
        usda_start_year = 2024
        usda_end_year = 2026

    try:
        records = asyncio.get_event_loop().run_until_complete(
            source.fetch_cold_storage(usda_start_year, usda_end_year)
        )

        for record in records:
            raw_data = record.model_dump(mode="json")
            row = RawUSDAColdStorage(
                id=uuid.uuid4(),
                source="seed" if usda_source.data_source_mode == "seed" else "usda_nass",
                raw_data=raw_data,
            )
            session.add(row)

        total_count = len(records)
        context.log.info(f"Ingested {total_count} USDA cold storage records")

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    context.log.info(f"Total USDA cold storage records ingested: {total_count}")
    return Output(
        None,
        metadata={
            "record_count": total_count,
            "source": usda_source.data_source_mode,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )


@asset(
    group_name="ingestion",
    description="Ingest NDPSR dairy spot prices and FMMO class prices from AMS DataMart",
)
def ingest_usda_ndpsr(
    context: AssetExecutionContext,
    ams_source: AMSSourceResource,
    database: DatabaseResource,
) -> Output[None]:
    """Fetch NDPSR spot prices and FMMO class prices from AMS DataMart.

    Report 2993: weekly NDPSR prices for butter, cheddar blocks,
    cheddar barrels, dry whey and NFDM.
    Report 2991: monthly Class III and Class IV milk prices.
    """
    source = ams_source.get_source()
    session = database.get_session()
    total_count = 0

    if ams_source.data_source_mode == "live":
        end = date.today()
        start = end - timedelta(days=730)
    else:
        start = SEED_START
        end = SEED_END

    try:
        records = asyncio.get_event_loop().run_until_complete(source.fetch_all_prices(start, end))

        for record in records:
            row = RawUSDANdpsr(
                id=uuid.uuid4(),
                source=("seed" if ams_source.data_source_mode == "seed" else "ams_datamart"),
                raw_data=record,
            )
            session.add(row)

        total_count = len(records)
        context.log.info(f"Ingested {total_count} AMS NDPSR/FMMO records")

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    context.log.info(f"Total AMS records ingested: {total_count}")
    return Output(
        None,
        metadata={
            "record_count": total_count,
            "source": ams_source.data_source_mode,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )


@asset(
    group_name="ingestion",
    description="Ingest CFTC Commitments of Traders data for dairy futures",
)
def ingest_cftc_cot(
    context: AssetExecutionContext,
    cftc_source: CFTCSourceResource,
    database: DatabaseResource,
) -> Output[None]:
    """Fetch weekly COT positioning data for dairy futures.

    Downloads disaggregated COT report data from the CFTC, filtered to
    dairy contracts. Stores open interest and positioning by trader
    category (producer/merchant, managed money, swap dealer, other).
    """
    source = cftc_source.get_source()
    session = database.get_session()
    total_count = 0

    # Pull 2+ years of weekly data for meaningful percentile calculations
    if cftc_source.data_source_mode == "live":
        end_year = date.today().year
        start_year = end_year - 2
    else:
        start_year = 2024
        end_year = 2026

    source_label = "seed" if cftc_source.data_source_mode == "seed" else "cftc"

    try:
        records = asyncio.get_event_loop().run_until_complete(
            source.fetch_cot_data(start_year, end_year)
        )

        for record in records:
            row = RawCFTCCot(
                id=uuid.uuid4(),
                source=source_label,
                raw_data=record,
            )
            session.add(row)

        total_count = len(records)
        context.log.info(f"Ingested {total_count} CFTC COT records")

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    context.log.info(f"Total CFTC COT records ingested: {total_count}")
    return Output(
        None,
        metadata={
            "record_count": total_count,
            "source": source_label,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )
