"""Dagster Definitions entry point.

Wires together all assets (ingestion + dbt), resources, schedules and sensors.
Launch with: dagster dev -f pipelines/definitions.py
"""

import os

from dagster import Definitions
from dagster_dbt import DbtCliResource

from pipelines.assets.cache import warm_curve_cache
from pipelines.assets.dbt_assets import DBT_PROJECT_DIR, all_dbt_models
from pipelines.assets.eia_ingestion import ingest_eia_energy
from pipelines.assets.forward_curves import forward_curves
from pipelines.assets.ingestion import (
    ingest_cftc_cot,
    ingest_cme_settlements,
    ingest_fred_rates,
    ingest_usda_cold_storage,
    ingest_usda_dairy,
    ingest_usda_ndpsr,
)
from pipelines.assets.risk import var_calculator
from pipelines.resources import (
    AMSSourceResource,
    CFTCSourceResource,
    ConfigResource,
    DatabaseResource,
    EIASourceResource,
    FREDSourceResource,
    RedisResource,
    SettlementSourceResource,
    USDASourceResource,
)
from pipelines.schedules import (
    daily_settlement_schedule,
    monthly_usda_schedule,
    weekly_usda_schedule,
)
from pipelines.sensors import data_freshness_sensor
from src.core.config import get_settings

# Resolve per-source modes from Settings (env vars + .env file)
settings = get_settings()
seed_data_dir = os.environ.get("SEED_DATA_DIR", "data/seed")

defs = Definitions(
    assets=[
        ingest_cme_settlements,
        ingest_usda_dairy,
        ingest_usda_cold_storage,
        ingest_usda_ndpsr,
        ingest_fred_rates,
        ingest_eia_energy,
        ingest_cftc_cot,
        all_dbt_models,
        forward_curves,
        var_calculator,
        warm_curve_cache,
    ],
    resources={
        "database": DatabaseResource(
            connection_string=os.environ.get(
                "DATABASE_URL_SYNC",
                "postgresql://dairy_intel:dairy_intel@localhost:5432/dairy_intel",
            )
        ),
        "redis": RedisResource(url=os.environ.get("REDIS_URL", "redis://localhost:6379/0")),
        "config": ConfigResource(
            data_source_mode=settings.data_source_mode,
            seed_data_dir=seed_data_dir,
        ),
        "settlement_source": SettlementSourceResource(
            data_source_mode=settings.get_effective_source_mode("cme"),
            seed_data_dir=seed_data_dir,
        ),
        "usda_source": USDASourceResource(
            data_source_mode=settings.get_effective_source_mode("usda"),
            seed_data_dir=seed_data_dir,
            usda_nass_api_key=settings.usda_nass_api_key,
        ),
        "ams_source": AMSSourceResource(
            data_source_mode=settings.get_effective_source_mode("ams"),
            seed_data_dir=seed_data_dir,
        ),
        "fred_source": FREDSourceResource(
            data_source_mode=settings.get_effective_source_mode("fred"),
            seed_data_dir=seed_data_dir,
            fred_api_key=settings.fred_api_key,
        ),
        "eia_source": EIASourceResource(
            data_source_mode=settings.get_effective_source_mode("eia"),
            eia_api_key=settings.eia_api_key,
        ),
        "cftc_source": CFTCSourceResource(
            data_source_mode=settings.get_source_mode("cftc"),
            seed_data_dir=seed_data_dir,
        ),
        "dbt": DbtCliResource(
            project_dir=DBT_PROJECT_DIR,
            profiles_dir=DBT_PROJECT_DIR,
        ),
    },
    schedules=[
        daily_settlement_schedule,
        weekly_usda_schedule,
        monthly_usda_schedule,
    ],
    sensors=[
        data_freshness_sensor,
    ],
)
