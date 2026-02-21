"""Application configuration via pydantic-settings.

Reads from .env file and environment variables.
"""

from typing import Literal, cast

import structlog
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = structlog.get_logger(__name__)

SourceMode = Literal["seed", "live"]

# Map source name -> Settings field that holds the API key
# AMS DataMart and CME (via yfinance) require no key, so they are not in this map.
_SOURCE_KEY_MAP: dict[str, str] = {
    "usda": "usda_nass_api_key",
    "fred": "fred_api_key",
    "eia": "eia_api_key",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Database - async URL for application code (asyncpg)
    database_url: str = "postgresql+asyncpg://dairy_intel:dairy_intel@localhost:5432/dairy_intel"
    # Database - sync URL for Alembic and dbt (psycopg2)
    database_url_sync: str = "postgresql://dairy_intel:dairy_intel@localhost:5432/dairy_intel"
    # Dagster metadata store
    dagster_database_url: str = "postgresql://dagster:dagster@localhost:5432/dagster"

    # Database connection components (used by dbt profiles.yml)
    db_host: str = "localhost"
    db_port: int = 5432
    db_user: str = "dairy_intel"
    db_password: str = "dairy_intel"
    db_name: str = "dairy_intel"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Data Sources - global default
    data_source_mode: SourceMode = "seed"

    # Per-source overrides (None = use global default)
    cme_source_mode: SourceMode | None = None
    usda_source_mode: SourceMode | None = None
    ams_source_mode: SourceMode | None = None
    fred_source_mode: SourceMode | None = None
    eia_source_mode: SourceMode | None = None
    cftc_source_mode: SourceMode | None = None

    # API keys
    usda_nass_api_key: str = ""
    fred_api_key: str = ""
    eia_api_key: str = ""
    cme_username: str = ""
    cme_password: str = ""

    # Logging
    log_format: Literal["console", "json"] = "console"
    log_level: str = "INFO"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    def get_source_mode(self, source: str) -> SourceMode:
        """Return the per-source override if set, else the global default."""
        override = getattr(self, f"{source}_source_mode", None)
        if override is not None:
            return cast("SourceMode", override)
        return self.data_source_mode

    def get_effective_source_mode(self, source: str) -> SourceMode:
        """Return the resolved mode, falling back to seed if API key is missing.

        If the resolved mode is 'live' but the required API key is empty,
        logs a warning and returns 'seed'.
        """
        mode = self.get_source_mode(source)
        if mode == "live":
            key_field = _SOURCE_KEY_MAP.get(source)
            if key_field and not getattr(self, key_field, ""):
                logger.warning(
                    "source_mode_fallback",
                    source=source,
                    reason="no_api_key",
                    key_field=key_field,
                )
                return "seed"
        return mode


def get_settings() -> Settings:
    """Factory for Settings. Call once at startup and pass around."""
    return Settings()
