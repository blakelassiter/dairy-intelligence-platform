"""Health and readiness check endpoints."""

from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import JSONResponse

from src.api.dependencies import get_db_session, get_redis, get_settings
from src.api.schemas import SourceStatusResponse
from src.core.config import Settings
from src.models.sqlalchemy.staging import (
    RawCMESettlement,
    RawEIAEnergy,
    RawFREDRates,
    RawUSDADairy,
)

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness check")
async def health() -> dict[str, str]:
    """Returns ok if the service is running."""
    return {"status": "ok"}


@router.get("/ready", summary="Readiness check")
async def ready(
    db: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> JSONResponse:
    """Checks database and Redis connectivity. Returns 503 if either is down."""
    result: dict[str, str] = {"status": "ready", "database": "ok", "redis": "ok"}
    status_code = 200

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        result["database"] = "unavailable"
        result["status"] = "degraded"
        status_code = 503

    try:
        await redis.ping()  # type: ignore[misc]
    except Exception:
        result["redis"] = "unavailable"
        result["status"] = "degraded"
        status_code = 503

    return JSONResponse(content=result, status_code=status_code)


# Map source name -> staging table model
_SOURCE_TABLES = {
    "cme": RawCMESettlement,
    "usda": RawUSDADairy,
    "fred": RawFREDRates,
    "eia": RawEIAEnergy,
}


@router.get(
    "/health/sources",
    summary="Data source status",
    response_model=dict[str, SourceStatusResponse],
)
async def source_status(
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, SourceStatusResponse]:
    """Return live/seed status and last ingestion time for each data source."""
    result: dict[str, SourceStatusResponse] = {}

    # Provider labels for live mode display
    _live_providers: dict[str, str] = {
        "cme": "live (yfinance)",
        "ams": "live (ams_datamart)",
    }

    for source_name, table_cls in _SOURCE_TABLES.items():
        mode = settings.get_effective_source_mode(source_name)
        raw_mode = settings.get_source_mode(source_name)
        reason = "no_api_key" if raw_mode == "live" and mode == "seed" else None

        display_mode = _live_providers.get(source_name, "live") if mode == "live" else mode

        last_ingestion = None
        try:
            row = await db.execute(select(func.max(table_cls.ingested_at)))  # type: ignore[attr-defined]
            last_ingestion = row.scalar_one_or_none()
        except Exception:
            pass

        result[source_name] = SourceStatusResponse(
            mode=display_mode,
            reason=reason,
            last_ingestion=last_ingestion,
        )

    return result
