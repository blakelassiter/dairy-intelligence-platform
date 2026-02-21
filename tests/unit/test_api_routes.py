"""Tests for FastAPI routes using TestClient with mocked DB and Redis."""

from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.api.dependencies import get_db_session, get_redis

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def mock_db():
    """Return a mock AsyncSession that yields row tuples."""
    session = AsyncMock()
    return session


@pytest.fixture()
def mock_redis():
    """Return a mock Redis client."""
    redis = AsyncMock()
    redis.ping = AsyncMock(return_value=True)
    return redis


@pytest.fixture()
def client(mock_db, mock_redis):
    """TestClient with dependency overrides for DB and Redis."""
    app = create_app()

    async def override_db():
        yield mock_db

    async def override_redis():
        return mock_redis

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_redis] = override_redis

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_result(rows):
    """Build a mock SQLAlchemy result from a list of tuples."""
    result = MagicMock()
    result.fetchall.return_value = rows
    result.scalar.return_value = rows[0][0] if rows else None
    return result


# ---------------------------------------------------------------------------
# Health endpoints
# ---------------------------------------------------------------------------


class TestHealth:
    def test_health_returns_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    def test_ready_all_healthy(self, client, mock_db, mock_redis):
        mock_db.execute = AsyncMock(return_value=MagicMock())
        mock_redis.ping = AsyncMock(return_value=True)
        resp = client.get("/ready")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ready"
        assert data["database"] == "ok"
        assert data["redis"] == "ok"

    def test_ready_db_down(self, client, mock_db, mock_redis):
        mock_db.execute = AsyncMock(side_effect=ConnectionError("db down"))
        mock_redis.ping = AsyncMock(return_value=True)
        resp = client.get("/ready")
        assert resp.status_code == 503
        assert resp.json()["database"] == "unavailable"

    def test_ready_redis_down(self, client, mock_db, mock_redis):
        mock_db.execute = AsyncMock(return_value=MagicMock())
        mock_redis.ping = AsyncMock(side_effect=ConnectionError("redis down"))
        resp = client.get("/ready")
        assert resp.status_code == 503
        assert resp.json()["redis"] == "unavailable"


# ---------------------------------------------------------------------------
# Commodities
# ---------------------------------------------------------------------------


class TestCommodities:
    def test_list_commodities(self, client, mock_db):
        rows = [
            (
                "DC",
                "Class III Milk",
                "dairy",
                "CME",
                Decimal("200000"),
                "USD/cwt",
                Decimal("0.01"),
                24,
                "cash",
            ),
            (
                "CSC",
                "Cheese",
                "dairy",
                "CME",
                Decimal("20000"),
                "USD/lb",
                Decimal("0.001"),
                24,
                "cash",
            ),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))
        resp = client.get("/commodities")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["symbol"] == "DC"
        assert data[1]["symbol"] == "CSC"


# ---------------------------------------------------------------------------
# Curves
# ---------------------------------------------------------------------------


class TestCurves:
    def test_get_curve_db_fallback(self, client, mock_db):
        """Cache miss falls back to database."""
        date_result = MagicMock()
        date_result.scalar.return_value = date(2025, 10, 15)

        curve_rows = [
            (date(2025, 11, 1), Decimal("19.50"), 17, True, "cubic_spline"),
            (date(2025, 12, 1), Decimal("19.75"), 47, False, "cubic_spline"),
            (date(2026, 1, 1), Decimal("20.00"), 78, True, "cubic_spline"),
        ]
        curve_result = _make_result(curve_rows)

        mock_db.execute = AsyncMock(side_effect=[date_result, curve_result])

        with patch("src.api.routes.curves.get_latest_curve", new_callable=AsyncMock) as mock_cache:
            mock_cache.return_value = None
            resp = client.get("/curves/DC")

        assert resp.status_code == 200
        data = resp.json()
        assert data["commodity_symbol"] == "DC"
        assert len(data["points"]) == 3
        assert data["knot_count"] == 2
        assert resp.headers.get("X-Cache") == "MISS"

    def test_get_curve_cache_hit(self, client, mock_redis):
        """Cached curve returns with X-Cache: HIT."""
        cached = MagicMock()
        cached.commodity_symbol = "DC"
        cached.as_of_date = date(2025, 10, 15)
        cached.interpolation_method = "cubic_spline"
        cached.knot_count = 2
        cached.arbitrage_violations = 0

        p1 = MagicMock()
        p1.curve_date = date(2025, 11, 1)
        p1.interpolated_price = Decimal("19.50")
        p1.days_to_delivery = 17
        p1.is_knot_point = True
        cached.points = [p1]

        with patch("src.api.routes.curves.get_latest_curve", new_callable=AsyncMock) as mock_cache:
            mock_cache.return_value = cached
            resp = client.get("/curves/DC")

        assert resp.status_code == 200
        assert resp.headers.get("X-Cache") == "HIT"

    def test_get_curve_invalid_commodity(self, client):
        resp = client.get("/curves/INVALID")
        assert resp.status_code == 404

    def test_get_curve_history(self, client, mock_db):
        date_result = MagicMock()
        date_result.scalar.return_value = date(2025, 10, 15)

        closest_result = MagicMock()
        closest_result.scalar.return_value = date(2025, 10, 15)

        curve_rows = [
            (date(2025, 11, 1), Decimal("19.50"), 17, True, "cubic_spline"),
        ]
        curve_result = _make_result(curve_rows)

        # History calls: max_date, then for each target (3): closest + points
        mock_db.execute = AsyncMock(
            side_effect=[
                date_result,  # MAX(as_of_date)
                closest_result,  # closest for target 1
                curve_result,  # points for target 1
                closest_result,  # closest for target 2
                curve_result,  # points for target 2
                closest_result,  # closest for target 3
                curve_result,  # points for target 3
            ]
        )

        resp = client.get("/curves/DC/history")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1


# ---------------------------------------------------------------------------
# Settlements
# ---------------------------------------------------------------------------


class TestSettlements:
    def test_get_settlements(self, client, mock_db):
        rows = [
            ("DC", date(2025, 11, 1), date(2025, 10, 15), Decimal("19.50"), 1200, 50000),
            ("DC", date(2025, 12, 1), date(2025, 10, 15), Decimal("19.75"), 800, 42000),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/settlements/DC")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["commodity_symbol"] == "DC"
        assert data[0]["price"] == "19.500000"

    def test_settlements_invalid_commodity(self, client):
        resp = client.get("/settlements/NOPE")
        assert resp.status_code == 404

    def test_settlements_with_filters(self, client, mock_db):
        rows = [
            ("DC", date(2025, 11, 1), date(2025, 10, 15), Decimal("19.50"), None, None),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/settlements/DC?start_date=2025-10-01&end_date=2025-10-31&limit=10")
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Margins
# ---------------------------------------------------------------------------


class TestMargins:
    def test_get_crush_margins(self, client, mock_db):
        rows = [
            (
                date(2025, 10, 15),
                date(2025, 11, 1),
                Decimal("3.50"),
                Decimal("19.50"),
                Decimal("1.85"),
                Decimal("0.45"),
                Decimal("10.0"),
                Decimal("5.8"),
            ),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/margins/crush")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["crush_margin"] == "3.500000"

    def test_get_basis(self, client, mock_db):
        rows = [
            (
                "DC",
                date(2025, 10, 15),
                date(2025, 11, 1),
                Decimal("19.50"),
                Decimal("-0.25"),
                Decimal("-0.20"),
                Decimal("0.10"),
            ),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/margins/basis/DC")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["commodity_symbol"] == "DC"


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------


class TestAnalytics:
    def test_get_seasonality(self, client, mock_db):
        rows = [
            (
                "DC",
                date(2025, 10, 15),
                date(2025, 11, 1),
                Decimal("19.50"),
                Decimal("18.00"),
                Decimal("1.20"),
                Decimal("8.33"),
                Decimal("1.25"),
            ),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/analytics/seasonality/DC")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["current_price"] == "19.500000"

    def test_get_anomalies(self, client, mock_db):
        rows = [
            (
                "DC",
                date(2025, 10, 15),
                date(2025, 11, 1),
                Decimal("19.50"),
                Decimal("18.50"),
                Decimal("0.40"),
                Decimal("2.50"),
                True,
            ),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/analytics/anomalies")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["is_anomaly"] is True

    def test_anomalies_with_commodity_filter(self, client, mock_db):
        rows = []
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/analytics/anomalies?commodity=DC&limit=10")
        assert resp.status_code == 200
        assert resp.json() == []


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------


class TestMiddleware:
    def test_response_has_timing_header(self, client):
        resp = client.get("/health")
        assert "X-Response-Time-Ms" in resp.headers
        assert float(resp.headers["X-Response-Time-Ms"]) >= 0

    def test_response_has_request_id(self, client):
        resp = client.get("/health")
        assert "X-Request-Id" in resp.headers
        assert len(resp.headers["X-Request-Id"]) == 36  # UUID format
