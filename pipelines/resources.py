"""Dagster resources for database, Redis, source adapters and configuration.

Source adapter resources use DATA_SOURCE_MODE to switch between seed and live
implementations. Assets always call the same protocol methods regardless of mode.
"""

from pathlib import Path

from dagster import ConfigurableResource
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


class DatabaseResource(ConfigurableResource):
    """Wraps a SQLAlchemy sync connection for Dagster assets.

    Dagster typically uses synchronous database operations.
    """

    connection_string: str = "postgresql://dairy_intel:dairy_intel@localhost:5432/dairy_intel"

    def get_session(self) -> Session:
        engine = create_engine(self.connection_string, pool_pre_ping=True)
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        return factory()


class RedisResource(ConfigurableResource):
    """Wraps a Redis connection for Dagster assets."""

    url: str = "redis://localhost:6379/0"


class ConfigResource(ConfigurableResource):
    """Application config exposed as a Dagster resource."""

    data_source_mode: str = "seed"
    seed_data_dir: str = "data/seed"


class SettlementSourceResource(ConfigurableResource):
    """Source adapter for CME settlement data.

    In seed mode, reads from CSV files. In live mode, fetches real
    settlement prices from Yahoo Finance (no API key required).
    """

    data_source_mode: str = "seed"
    seed_data_dir: str = "data/seed"

    def get_source(self):  # noqa: ANN201
        if self.data_source_mode == "live":
            from src.sources.yfinance.client import YFinanceSettlementSource

            return YFinanceSettlementSource()

        from src.sources.seed.file_source import SeedSettlementSource

        return SeedSettlementSource(data_dir=Path(self.seed_data_dir))


class USDASourceResource(ConfigurableResource):
    """Source adapter for USDA dairy data.

    In seed mode, reads from CSV files. In live mode, calls USDA NASS API.
    """

    data_source_mode: str = "seed"
    seed_data_dir: str = "data/seed"
    usda_nass_api_key: str = ""

    def get_source(self):  # noqa: ANN201
        if self.data_source_mode == "live":
            from src.sources.usda.nass import USDANASSClient

            return USDANASSClient(api_key=self.usda_nass_api_key)

        from src.sources.seed.file_source import SeedUSDASource

        return SeedUSDASource(data_dir=Path(self.seed_data_dir))


class AMSSourceResource(ConfigurableResource):
    """Source adapter for AMS DataMart NDPSR and FMMO data.

    AMS DataMart is a public API requiring no key, so live mode is the
    default. Falls back to seed CSV when explicitly set to seed mode.
    """

    data_source_mode: str = "live"
    seed_data_dir: str = "data/seed"

    def get_source(self):  # noqa: ANN201
        if self.data_source_mode == "seed":
            from src.sources.seed.file_source import SeedAMSSource

            return SeedAMSSource(data_dir=Path(self.seed_data_dir))

        from src.sources.ams.datamart import AMSDataMartClient

        return AMSDataMartClient()


class FREDSourceResource(ConfigurableResource):
    """Source adapter for FRED economic data.

    In seed mode, reads from CSV files. In live mode, calls FRED API.
    """

    data_source_mode: str = "seed"
    seed_data_dir: str = "data/seed"
    fred_api_key: str = ""

    def get_source(self):  # noqa: ANN201
        if self.data_source_mode == "live":
            from src.sources.fred.client import FREDClient

            return FREDClient(api_key=self.fred_api_key)

        from src.sources.seed.file_source import SeedFREDSource

        return SeedFREDSource(data_dir=Path(self.seed_data_dir))


class EIASourceResource(ConfigurableResource):
    """Source adapter for EIA energy data.

    In seed mode, returns synthetic energy observations.
    In live mode, calls the EIA API v2.
    """

    data_source_mode: str = "seed"
    eia_api_key: str = ""

    def get_source(self):  # noqa: ANN201
        if self.data_source_mode == "live":
            from src.sources.eia.client import EIAClient

            return EIAClient(api_key=self.eia_api_key)

        from src.sources.seed.eia_seed import SeedEIASource

        return SeedEIASource()


class CFTCSourceResource(ConfigurableResource):
    """Source adapter for CFTC Commitments of Traders data.

    CFTC data is freely available with no API key required.
    In seed mode, reads from CSV file. In live mode, downloads
    from CFTC website via the cot_reports library.
    """

    data_source_mode: str = "seed"
    seed_data_dir: str = "data/seed"

    def get_source(self):  # noqa: ANN201
        if self.data_source_mode == "live":
            from src.sources.cftc.client import CFTCClient

            return CFTCClient()

        from src.sources.seed.file_source import SeedCFTCSource

        return SeedCFTCSource(data_dir=Path(self.seed_data_dir))
