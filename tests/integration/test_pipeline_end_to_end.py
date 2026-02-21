"""End-to-end pipeline integration tests.

Requires running TimescaleDB and Redis. Validates the full data flow:
seed ingestion -> staging tables -> dbt models -> forward curves -> Redis cache.
"""

import pytest
import redis as sync_redis
from sqlalchemy import create_engine, text

from tests.integration.conftest import skip_without_services


@skip_without_services
class TestPipelineEndToEnd:
    """Full pipeline validation against real services."""

    @pytest.fixture(autouse=True)
    def _setup(self, db_url_sync: str, redis_url: str) -> None:
        self.engine = create_engine(db_url_sync)
        self.redis = sync_redis.from_url(redis_url)

    def _count_rows(self, query: str) -> int:
        with self.engine.connect() as conn:
            result = conn.execute(text(query))
            count = result.scalar()
            return count if count is not None else 0

    def test_staging_tables_have_data(self) -> None:
        """Verify seed data was ingested into staging tables."""
        cme_count = self._count_rows("SELECT COUNT(*) FROM staging.raw_cme_settlements")
        usda_count = self._count_rows("SELECT COUNT(*) FROM staging.raw_usda_dairy")
        fred_count = self._count_rows("SELECT COUNT(*) FROM staging.raw_fred_rates")

        assert cme_count > 0, "staging.raw_cme_settlements should have rows"
        assert usda_count > 0, "staging.raw_usda_dairy should have rows"
        assert fred_count > 0, "staging.raw_fred_rates should have rows"

    def test_market_tables_have_data(self) -> None:
        """Verify dbt market models produced data."""
        settlements = self._count_rows("SELECT COUNT(*) FROM market.mkt_daily_settlements")
        assert settlements > 0, "market.mkt_daily_settlements should have rows"

    def test_analytics_tables_have_data(self) -> None:
        """Verify dbt analytics models produced data."""
        margins = self._count_rows("SELECT COUNT(*) FROM analytics.crush_margins")
        assert margins > 0, "analytics.crush_margins should have rows"

    def test_commodity_specs_include_dairy(self) -> None:
        """Verify dairy commodity specs are seeded."""
        with self.engine.connect() as conn:
            result = conn.execute(
                text("SELECT COUNT(*) FROM commodity_specs WHERE asset_class = 'dairy'")
            )
            count = result.scalar()
            assert count == 7, f"Expected 7 dairy specs, got {count}"

    def test_commodity_specs_include_energy(self) -> None:
        """Verify energy commodity specs are seeded."""
        with self.engine.connect() as conn:
            result = conn.execute(
                text("SELECT COUNT(*) FROM commodity_specs WHERE asset_class = 'energy'")
            )
            count = result.scalar()
            assert count == 2, f"Expected 2 energy specs (CL, NG), got {count}"

    def test_forward_curves_exist(self) -> None:
        """Verify forward curves were constructed."""
        with self.engine.connect() as conn:
            result = conn.execute(
                text("""
                    SELECT COUNT(DISTINCT commodity_symbol)
                    FROM analytics.forward_curves
                """)
            )
            count = result.scalar()
            assert count is not None and count > 0, "Should have curves for at least one commodity"

    def test_forward_curve_points_ordered(self) -> None:
        """Verify curve points are ordered by delivery date."""
        with self.engine.connect() as conn:
            result = conn.execute(
                text("""
                    SELECT commodity_symbol, as_of_date, curve_date, prev_date
                    FROM (
                        SELECT commodity_symbol, as_of_date, curve_date,
                               LAG(curve_date) OVER (
                                   PARTITION BY commodity_symbol, as_of_date
                                   ORDER BY curve_date
                               ) as prev_date
                        FROM analytics.forward_curves
                    ) sub
                    WHERE prev_date > curve_date
                    LIMIT 1
                """)
            )
            # If no rows returned, all points are properly ordered
            violations = result.fetchall()
            assert len(violations) == 0, "Curve points should be ordered by date"

    def test_settlement_prices_positive(self) -> None:
        """All settlement prices should be strictly positive."""
        with self.engine.connect() as conn:
            result = conn.execute(
                text("""
                    SELECT COUNT(*) FROM market.mkt_daily_settlements
                    WHERE settlement_price <= 0
                """)
            )
            count = result.scalar()
            assert count == 0, "No settlement prices should be <= 0"

    def test_redis_has_cached_curves(self) -> None:
        """Verify Redis cache was warmed with curve data."""
        keys = self.redis.keys("curve:*")
        assert len(keys) > 0, "Redis should have cached curve keys after cache warming"

    def test_no_schema_drift(self) -> None:
        """Verify all expected schemas exist."""
        with self.engine.connect() as conn:
            result = conn.execute(
                text("""
                    SELECT schema_name FROM information_schema.schemata
                    WHERE schema_name IN ('staging', 'market', 'analytics')
                    ORDER BY schema_name
                """)
            )
            schemas = [r[0] for r in result.fetchall()]
            assert schemas == ["analytics", "market", "staging"]
