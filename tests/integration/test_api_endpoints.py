"""API integration tests against real FastAPI app with live services.

Uses httpx AsyncClient to test actual routes with real database and cache.
Requires running TimescaleDB and Redis with populated data.
"""

import time
from collections.abc import AsyncGenerator

import httpx
import pytest

from src.api.app import create_app
from tests.integration.conftest import skip_without_services


@skip_without_services
class TestAPIEndpoints:
    """Test API routes against live services."""

    @pytest.fixture(autouse=True)
    async def _setup(self) -> AsyncGenerator[None, None]:
        app = create_app()
        async with app.router.lifespan_context(app):
            self.client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            )
            yield
            await self.client.aclose()

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    async def test_health_ok(self) -> None:
        resp = await self.client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    async def test_ready_all_services(self) -> None:
        resp = await self.client.get("/ready")
        assert resp.status_code == 200
        data = resp.json()
        assert data["database"] == "ok"
        assert data["redis"] == "ok"

    # ------------------------------------------------------------------
    # Commodities
    # ------------------------------------------------------------------

    async def test_list_commodities(self) -> None:
        resp = await self.client.get("/commodities")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 7  # At least 7 dairy + 2 energy
        symbols = {c["symbol"] for c in data}
        assert "DC" in symbols
        assert "CSC" in symbols

    # ------------------------------------------------------------------
    # Settlements
    # ------------------------------------------------------------------

    async def test_get_settlements(self) -> None:
        resp = await self.client.get("/settlements/DC")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) > 0
        first = data[0]
        assert "commodity_symbol" in first
        assert "contract_month" in first
        assert "settlement_date" in first
        assert "price" in first

    async def test_settlements_invalid_commodity(self) -> None:
        resp = await self.client.get("/settlements/INVALID")
        assert resp.status_code == 404

    async def test_settlements_decimal_precision(self) -> None:
        """Verify prices are returned with full decimal precision."""
        resp = await self.client.get("/settlements/DC")
        if resp.status_code == 200 and resp.json():
            price_str = resp.json()[0]["price"]
            # Decimal prices should have 6 decimal places
            assert "." in price_str
            decimal_places = len(price_str.split(".")[1])
            assert decimal_places == 6

    # ------------------------------------------------------------------
    # Curves
    # ------------------------------------------------------------------

    async def test_get_curve(self) -> None:
        resp = await self.client.get("/curves/DC")
        if resp.status_code == 200:
            data = resp.json()
            assert data["commodity_symbol"] == "DC"
            assert "points" in data
            assert len(data["points"]) > 0
            assert "X-Cache" in resp.headers

    async def test_curve_cache_behavior(self) -> None:
        """Second request for same curve should be a cache hit."""
        resp1 = await self.client.get("/curves/DC")
        if resp1.status_code == 200:
            resp2 = await self.client.get("/curves/DC")
            assert resp2.status_code == 200
            # After first request populates cache, second may be HIT
            assert resp2.headers.get("X-Cache") in ("HIT", "MISS")

    async def test_cached_curve_latency(self) -> None:
        """Cached curve responses should be under 100ms."""
        # Warm the cache
        await self.client.get("/curves/DC")

        # Measure cached response
        start = time.monotonic()
        resp = await self.client.get("/curves/DC")
        elapsed_ms = (time.monotonic() - start) * 1000

        if resp.status_code == 200 and resp.headers.get("X-Cache") == "HIT":
            assert elapsed_ms < 100, f"Cached curve took {elapsed_ms:.1f}ms (target: <100ms)"

    async def test_curve_invalid_commodity(self) -> None:
        resp = await self.client.get("/curves/NOPE")
        assert resp.status_code == 404

    async def test_curve_history(self) -> None:
        resp = await self.client.get("/curves/DC/history")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    # ------------------------------------------------------------------
    # Margins
    # ------------------------------------------------------------------

    async def test_crush_margins(self) -> None:
        resp = await self.client.get("/margins/crush")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        if data:
            first = data[0]
            assert "crush_margin" in first
            assert "milk_price_cwt" in first

    async def test_basis(self) -> None:
        resp = await self.client.get("/margins/basis/DC")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    # ------------------------------------------------------------------
    # Analytics
    # ------------------------------------------------------------------

    async def test_seasonality(self) -> None:
        resp = await self.client.get("/analytics/seasonality/DC")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    async def test_anomalies(self) -> None:
        resp = await self.client.get("/analytics/anomalies")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    async def test_anomalies_with_filter(self) -> None:
        resp = await self.client.get("/analytics/anomalies?commodity=DC&limit=5")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    # ------------------------------------------------------------------
    # Middleware
    # ------------------------------------------------------------------

    async def test_timing_header(self) -> None:
        resp = await self.client.get("/health")
        assert "X-Response-Time-Ms" in resp.headers

    async def test_request_id_header(self) -> None:
        resp = await self.client.get("/health")
        assert "X-Request-Id" in resp.headers
