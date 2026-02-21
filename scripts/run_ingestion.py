"""Run all ingestion assets directly (outside Dagster) for pipeline verification.

Each source tries live mode first and falls back to seed on failure.
"""

import asyncio
import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from dateutil.relativedelta import relativedelta
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

# Project root
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DB_URL = "postgresql://dairy_intel:dairy_intel@localhost:5432/dairy_intel"
SEED_DIR = ROOT / "data" / "seed"

DAIRY_SYMBOLS = ["DC", "GDK", "CSC", "BLK", "CB", "GNF", "DY"]
FRED_SERIES = [
    "DGS3MO",
    "DGS1",
    "DGS2",
    "DGS5",
    "DGS10",
    "PMAIZMTUSDM",
    "PSOYBUSDM",
    "PSMEAUSDM",
    "WPU012202",
    "WPU01830131",
]
SEED_START = date(2024, 8, 1)
SEED_END = date(2026, 2, 18)


def get_session() -> Session:
    engine = create_engine(DB_URL, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


def _get_settings():
    """Load Settings (reads .env for API keys and source modes)."""
    from src.core.config import get_settings

    return get_settings()


def clear_staging(session: Session) -> None:
    """Truncate all staging tables for a clean run."""
    tables = [
        "staging.raw_cme_settlements",
        "staging.raw_usda_dairy",
        "staging.raw_fred_rates",
        "staging.raw_eia_energy",
        "staging.raw_usda_cold_storage",
        "staging.raw_usda_ndpsr",
        "staging.raw_cftc_cot",
    ]
    for t in tables:
        session.execute(text(f"TRUNCATE TABLE {t}"))
    session.commit()
    print("Cleared all staging tables.")


def ingest_cme(session: Session) -> dict:
    """Ingest CME settlements - try yfinance live, fall back to seed."""
    from src.models.sqlalchemy.staging import RawCMESettlement

    # Try live first
    try:
        from src.sources.yfinance.client import YFinanceSettlementSource

        source = YFinanceSettlementSource(delay_seconds=0.3)
        today = date.today()
        cme_start = today - relativedelta(months=24)
        cme_end = today
        total = 0

        for symbol in DAIRY_SYMBOLS:
            print(f"  CME {symbol}: fetching from yfinance...")
            settlements = asyncio.get_event_loop().run_until_complete(
                source.fetch_settlements(symbol, cme_start, cme_end)
            )
            if settlements:
                symbol_source = "yfinance"
            else:
                print(f"  CME {symbol}: no yfinance data, using seed...")
                settlements = _load_cme_seed(symbol)
                symbol_source = "seed"

            for s in settlements:
                raw_data = {
                    "commodity_symbol": s.commodity_symbol,
                    "contract_month": s.contract_month.isoformat(),
                    "settlement_date": s.settlement_date.isoformat(),
                    "settlement_price": str(s.price),
                    "volume": s.volume,
                    "open_interest": s.open_interest,
                }
                session.add(
                    RawCMESettlement(id=uuid.uuid4(), source=symbol_source, raw_data=raw_data)
                )
            total += len(settlements)
            print(f"  CME {symbol}: {len(settlements)} records ({symbol_source})")

        session.commit()
        return {"source": "cme", "mode": "live/seed hybrid", "records": total}

    except Exception as e:
        session.rollback()
        print(f"  CME live failed: {e}. Falling back to full seed...")
        return _ingest_cme_seed(session)


def _load_cme_seed(symbol: str):
    """Load seed data for a single CME symbol."""
    from src.sources.seed.file_source import SeedSettlementSource

    source = SeedSettlementSource(data_dir=SEED_DIR)
    return asyncio.get_event_loop().run_until_complete(
        source.fetch_settlements(symbol, SEED_START, SEED_END)
    )


def _ingest_cme_seed(session: Session) -> dict:
    """Full seed fallback for CME."""
    from src.models.sqlalchemy.staging import RawCMESettlement
    from src.sources.seed.file_source import SeedSettlementSource

    source = SeedSettlementSource(data_dir=SEED_DIR)
    total = 0

    for symbol in DAIRY_SYMBOLS:
        settlements = asyncio.get_event_loop().run_until_complete(
            source.fetch_settlements(symbol, SEED_START, SEED_END)
        )
        for s in settlements:
            raw_data = {
                "commodity_symbol": s.commodity_symbol,
                "contract_month": s.contract_month.isoformat(),
                "settlement_date": s.settlement_date.isoformat(),
                "settlement_price": str(s.price),
                "volume": s.volume,
                "open_interest": s.open_interest,
            }
            session.add(RawCMESettlement(id=uuid.uuid4(), source="seed", raw_data=raw_data))
        total += len(settlements)
        print(f"  CME {symbol}: {len(settlements)} records (seed)")

    session.commit()
    return {"source": "cme", "mode": "seed", "records": total}


def ingest_usda_dairy(session: Session) -> dict:
    """Ingest USDA dairy data - try NASS API live, fall back to seed."""
    from src.models.sqlalchemy.staging import RawUSDADairy

    settings = _get_settings()
    api_key = settings.usda_nass_api_key

    if api_key:
        try:
            from src.sources.usda.nass import USDANASSClient

            source = USDANASSClient(api_key=api_key)
            end_year = date.today().year
            start_year = end_year - 1
            source_label = "usda_nass"
            total = 0

            print("  USDA: fetching from NASS API (live)...")
            production = asyncio.get_event_loop().run_until_complete(
                source.fetch_dairy_production(start_year, end_year)
            )
            for rec in production:
                session.add(
                    RawUSDADairy(
                        id=uuid.uuid4(),
                        source=source_label,
                        raw_data=rec.model_dump(mode="json"),
                    )
                )
            total += len(production)
            print(f"  USDA production: {len(production)} records (live)")

            prices = asyncio.get_event_loop().run_until_complete(
                source.fetch_dairy_prices(start_year, end_year)
            )
            for rec in prices:
                session.add(
                    RawUSDADairy(
                        id=uuid.uuid4(),
                        source=source_label,
                        raw_data=rec.model_dump(mode="json"),
                    )
                )
            total += len(prices)
            print(f"  USDA prices: {len(prices)} records (live)")

            session.commit()
            return {"source": "usda_dairy", "mode": "live", "records": total}

        except Exception as e:
            session.rollback()
            print(f"  USDA live failed: {e}. Falling back to seed...")

    return _ingest_usda_dairy_seed(session)


def _ingest_usda_dairy_seed(session: Session) -> dict:
    """Seed fallback for USDA dairy."""
    from src.models.sqlalchemy.staging import RawUSDADairy
    from src.sources.seed.file_source import SeedUSDASource

    source = SeedUSDASource(data_dir=SEED_DIR)
    total = 0

    production = asyncio.get_event_loop().run_until_complete(
        source.fetch_dairy_production(2024, 2026)
    )
    for rec in production:
        session.add(
            RawUSDADairy(
                id=uuid.uuid4(),
                source="seed",
                raw_data=rec.model_dump(mode="json"),
            )
        )
    total += len(production)
    print(f"  USDA production: {len(production)} records (seed)")

    prices = asyncio.get_event_loop().run_until_complete(source.fetch_dairy_prices(2024, 2026))
    for rec in prices:
        session.add(
            RawUSDADairy(
                id=uuid.uuid4(),
                source="seed",
                raw_data=rec.model_dump(mode="json"),
            )
        )
    total += len(prices)
    print(f"  USDA prices: {len(prices)} records (seed)")

    session.commit()
    return {"source": "usda_dairy", "mode": "seed", "records": total}


def ingest_cold_storage(session: Session) -> dict:
    """Ingest USDA cold storage - try NASS API live, fall back to seed."""
    from src.models.sqlalchemy.staging import RawUSDAColdStorage

    settings = _get_settings()
    api_key = settings.usda_nass_api_key

    if api_key:
        try:
            from src.sources.usda.nass import USDANASSClient

            source = USDANASSClient(api_key=api_key)
            end_year = date.today().year
            start_year = end_year - 4
            print("  Cold storage: fetching from NASS API (live)...")

            records = asyncio.get_event_loop().run_until_complete(
                source.fetch_cold_storage(start_year, end_year)
            )
            for rec in records:
                session.add(
                    RawUSDAColdStorage(
                        id=uuid.uuid4(),
                        source="usda_nass",
                        raw_data=rec.model_dump(mode="json"),
                    )
                )

            session.commit()
            print(f"  Cold storage: {len(records)} records (live)")
            return {"source": "cold_storage", "mode": "live", "records": len(records)}

        except Exception as e:
            session.rollback()
            print(f"  Cold storage live failed: {e}. Falling back to seed...")

    return _ingest_cold_storage_seed(session)


def _ingest_cold_storage_seed(session: Session) -> dict:
    """Seed fallback for cold storage."""
    from src.models.sqlalchemy.staging import RawUSDAColdStorage
    from src.sources.seed.file_source import SeedUSDASource

    source = SeedUSDASource(data_dir=SEED_DIR)
    records = asyncio.get_event_loop().run_until_complete(source.fetch_cold_storage(2024, 2026))

    for rec in records:
        session.add(
            RawUSDAColdStorage(
                id=uuid.uuid4(),
                source="seed",
                raw_data=rec.model_dump(mode="json"),
            )
        )

    session.commit()
    print(f"  Cold storage: {len(records)} records (seed)")
    return {"source": "cold_storage", "mode": "seed", "records": len(records)}


def ingest_ndpsr(session: Session) -> dict:
    """Ingest NDPSR prices - try AMS DataMart live, fall back to seed."""
    from src.models.sqlalchemy.staging import RawUSDANdpsr

    end = date.today()
    start = end - timedelta(days=730)

    try:
        from src.sources.ams.datamart import AMSDataMartClient

        source = AMSDataMartClient()
        print("  NDPSR: fetching from AMS DataMart (live)...")
        records = asyncio.get_event_loop().run_until_complete(source.fetch_all_prices(start, end))
        asyncio.get_event_loop().run_until_complete(source.close())

        if not records:
            raise ValueError("No records returned from AMS")

        for rec in records:
            session.add(RawUSDANdpsr(id=uuid.uuid4(), source="ams_datamart", raw_data=rec))
        session.commit()
        print(f"  NDPSR: {len(records)} records (live)")
        return {"source": "ndpsr", "mode": "live", "records": len(records)}

    except Exception as e:
        session.rollback()
        print(f"  NDPSR live failed: {e}. Using seed...")
        return _ingest_ndpsr_seed(session)


def _ingest_ndpsr_seed(session: Session) -> dict:
    """Seed fallback for NDPSR."""
    from src.models.sqlalchemy.staging import RawUSDANdpsr
    from src.sources.seed.file_source import SeedAMSSource

    source = SeedAMSSource(data_dir=SEED_DIR)
    records = asyncio.get_event_loop().run_until_complete(
        source.fetch_all_prices(SEED_START, SEED_END)
    )
    for rec in records:
        session.add(RawUSDANdpsr(id=uuid.uuid4(), source="seed", raw_data=rec))
    session.commit()
    print(f"  NDPSR: {len(records)} records (seed)")
    return {"source": "ndpsr", "mode": "seed", "records": len(records)}


def ingest_fred(session: Session) -> dict:
    """Ingest FRED rates - try FRED API live, fall back to seed."""
    from src.models.sqlalchemy.staging import RawFREDRates

    settings = _get_settings()
    api_key = settings.fred_api_key

    if api_key:
        try:
            from src.sources.fred.client import FREDClient

            source = FREDClient(api_key=api_key)
            fred_end = date.today()
            fred_start = fred_end - timedelta(days=730)
            total = 0

            print("  FRED: fetching from FRED API (live)...")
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
                    session.add(RawFREDRates(id=uuid.uuid4(), source="fred", raw_data=raw_data))
                total += len(observations)
                print(f"  FRED {series_id}: {len(observations)} records (live)")

            session.commit()
            return {"source": "fred", "mode": "live", "records": total}

        except Exception as e:
            session.rollback()
            print(f"  FRED live failed: {e}. Falling back to seed...")

    return _ingest_fred_seed(session)


def _ingest_fred_seed(session: Session) -> dict:
    """Seed fallback for FRED."""
    from src.models.sqlalchemy.staging import RawFREDRates
    from src.sources.seed.file_source import SeedFREDSource

    source = SeedFREDSource(data_dir=SEED_DIR)
    total = 0

    for series_id in FRED_SERIES:
        observations = asyncio.get_event_loop().run_until_complete(
            source.fetch_series(series_id, SEED_START, SEED_END)
        )
        for obs in observations:
            raw_data = {
                "series_id": obs.series_id,
                "observation_date": obs.observation_date.isoformat(),
                "value": str(obs.value) if obs.value is not None else None,
            }
            session.add(RawFREDRates(id=uuid.uuid4(), source="seed", raw_data=raw_data))
        total += len(observations)
        print(f"  FRED {series_id}: {len(observations)} records (seed)")

    session.commit()
    return {"source": "fred", "mode": "seed", "records": total}


def ingest_eia(session: Session) -> dict:
    """Ingest EIA energy - try EIA API live, fall back to seed."""
    from src.models.sqlalchemy.staging import RawEIAEnergy

    settings = _get_settings()
    api_key = settings.eia_api_key

    if api_key:
        try:
            from src.sources.eia.client import EIAClient

            source = EIAClient(api_key=api_key)
            eia_end = date.today()
            eia_start = eia_end - timedelta(days=730)
            total = 0

            print("  EIA: fetching from EIA API (live)...")
            for symbol in ["CL", "NG"]:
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
                    session.add(RawEIAEnergy(id=uuid.uuid4(), source="eia", raw_data=raw_data))
                total += len(observations)
                print(f"  EIA {symbol}: {len(observations)} records (live)")

            session.commit()
            return {"source": "eia", "mode": "live", "records": total}

        except Exception as e:
            session.rollback()
            print(f"  EIA live failed: {e}. Falling back to seed...")

    return _ingest_eia_seed(session)


def _ingest_eia_seed(session: Session) -> dict:
    """Seed fallback for EIA."""
    from src.models.sqlalchemy.staging import RawEIAEnergy
    from src.sources.seed.eia_seed import SeedEIASource

    source = SeedEIASource()
    total = 0

    for symbol in ["CL", "NG"]:
        observations = asyncio.get_event_loop().run_until_complete(
            source.fetch_energy_prices(symbol, SEED_START, SEED_END)
        )
        for obs in observations:
            raw_data = {
                "series_id": obs.series_id,
                "period": obs.period.isoformat(),
                "value": str(obs.value) if obs.value is not None else None,
                "unit": obs.unit,
            }
            session.add(RawEIAEnergy(id=uuid.uuid4(), source="seed", raw_data=raw_data))
        total += len(observations)
        print(f"  EIA {symbol}: {len(observations)} records (seed)")

    session.commit()
    return {"source": "eia", "mode": "seed", "records": total}


def ingest_cftc(session: Session) -> dict:
    """Ingest CFTC COT - try live, fall back to seed."""
    from src.models.sqlalchemy.staging import RawCFTCCot

    try:
        from src.sources.cftc.client import CFTCClient

        source = CFTCClient()
        print("  CFTC: fetching from CFTC website (live)...")
        records = asyncio.get_event_loop().run_until_complete(source.fetch_cot_data(2024, 2026))

        if not records:
            raise ValueError("No records returned from CFTC")

        for rec in records:
            session.add(RawCFTCCot(id=uuid.uuid4(), source="cftc", raw_data=rec))
        session.commit()
        print(f"  CFTC COT: {len(records)} records (live)")
        return {"source": "cftc", "mode": "live", "records": len(records)}

    except Exception as e:
        session.rollback()
        print(f"  CFTC live failed: {e}. Using seed...")
        return _ingest_cftc_seed(session)


def _ingest_cftc_seed(session: Session) -> dict:
    """Seed fallback for CFTC."""
    from src.models.sqlalchemy.staging import RawCFTCCot
    from src.sources.seed.file_source import SeedCFTCSource

    source = SeedCFTCSource(data_dir=SEED_DIR)
    records = asyncio.get_event_loop().run_until_complete(source.fetch_cot_data(2024, 2026))
    for rec in records:
        session.add(RawCFTCCot(id=uuid.uuid4(), source="seed", raw_data=rec))
    session.commit()
    print(f"  CFTC COT: {len(records)} records (seed)")
    return {"source": "cftc", "mode": "seed", "records": len(records)}


def main() -> None:
    print("=" * 60)
    print("Dairy Intelligence Platform - Full Ingestion Run")
    print(f"Started: {datetime.now(UTC).isoformat()}")
    print("=" * 60)

    session = get_session()

    # Clear existing data for clean run
    print("\nClearing staging tables...")
    clear_staging(session)

    results = []

    # Run each source
    print("\n--- CME Settlements (yfinance live) ---")
    results.append(ingest_cme(session))

    print("\n--- USDA Dairy (live/seed) ---")
    results.append(ingest_usda_dairy(session))

    print("\n--- USDA Cold Storage (live/seed) ---")
    results.append(ingest_cold_storage(session))

    print("\n--- NDPSR Spot Prices (AMS live) ---")
    results.append(ingest_ndpsr(session))

    print("\n--- FRED Rates (live/seed) ---")
    results.append(ingest_fred(session))

    print("\n--- EIA Energy (live/seed) ---")
    results.append(ingest_eia(session))

    print("\n--- CFTC COT (live) ---")
    results.append(ingest_cftc(session))

    session.close()

    # Summary
    print("\n" + "=" * 60)
    print("INGESTION SUMMARY")
    print("=" * 60)
    total = 0
    for r in results:
        total += r["records"]
        print(f"  {r['source']:20s}  {r['mode']:10s}  {r['records']:,} records")
    print(f"  {'TOTAL':20s}  {'':10s}  {total:,} records")
    print(f"\nCompleted: {datetime.now(UTC).isoformat()}")


if __name__ == "__main__":
    main()
