"""FastAPI application factory for the Dairy Intelligence Platform."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.middleware import RequestIDMiddleware, ResponseTimingMiddleware
from src.api.routes import (
    analytics,
    backtest,
    cold_storage,
    commodities,
    cot,
    curves,
    feed_costs,
    health,
    margins,
    market_drivers,
    ndpsr,
    pricing,
    risk,
    settlements,
    signals,
)
from src.core.config import get_settings
from src.core.database import create_async_session_factory
from src.core.logging import configure_logging
from src.core.redis import create_redis_client

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup and shutdown lifecycle for the application."""
    settings = get_settings()
    configure_logging(settings)

    app.state.settings = settings
    app.state.session_factory = create_async_session_factory(settings)
    app.state.redis = create_redis_client(settings)

    logger.info("api_startup", host=settings.api_host, port=settings.api_port)
    yield

    await app.state.redis.aclose()
    engine = app.state.session_factory.kw.get("bind")
    if engine:
        await engine.dispose()
    logger.info("api_shutdown")


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    app = FastAPI(
        title="Dairy Intelligence Platform API",
        description="Forward curve data, settlements and analytics for dairy futures",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Middleware (order matters - outermost first)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(ResponseTimingMiddleware)
    app.add_middleware(RequestIDMiddleware)

    # Routes
    app.include_router(health.router)
    app.include_router(commodities.router)
    app.include_router(curves.router)
    app.include_router(settlements.router)
    app.include_router(margins.router)
    app.include_router(analytics.router)
    app.include_router(feed_costs.router)
    app.include_router(cold_storage.router)
    app.include_router(ndpsr.router)
    app.include_router(signals.router)
    app.include_router(risk.router)
    app.include_router(market_drivers.router)
    app.include_router(cot.router)
    app.include_router(pricing.router)
    app.include_router(backtest.router)

    return app
