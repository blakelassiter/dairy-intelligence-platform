"""Integration test fixtures.

These tests require running TimescaleDB and Redis services.
Skip the entire module if services are unavailable.
"""

import os

import pytest
import redis


def _check_postgres() -> bool:
    """Check if TimescaleDB is reachable."""
    try:
        import psycopg2

        conn = psycopg2.connect(
            host=os.environ.get("DB_HOST", "localhost"),
            port=int(os.environ.get("DB_PORT", "5432")),
            user=os.environ.get("DB_USER", "dairy_intel"),
            password=os.environ.get("DB_PASSWORD", "dairy_intel"),
            dbname=os.environ.get("DB_NAME", "dairy_intel"),
            connect_timeout=3,
        )
        conn.close()
        return True
    except Exception:
        return False


def _check_redis() -> bool:
    """Check if Redis is reachable."""
    try:
        url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
        r = redis.from_url(url, socket_connect_timeout=3)
        r.ping()
        r.close()
        return True
    except Exception:
        return False


POSTGRES_AVAILABLE = _check_postgres()
REDIS_AVAILABLE = _check_redis()
SERVICES_AVAILABLE = POSTGRES_AVAILABLE and REDIS_AVAILABLE

skip_without_services = pytest.mark.skipif(
    not SERVICES_AVAILABLE,
    reason="Integration tests require running TimescaleDB and Redis",
)


@pytest.fixture(scope="session")
def db_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://dairy_intel:dairy_intel@localhost:5432/dairy_intel",
    )


@pytest.fixture(scope="session")
def db_url_sync() -> str:
    return os.environ.get(
        "DATABASE_URL_SYNC",
        "postgresql://dairy_intel:dairy_intel@localhost:5432/dairy_intel",
    )


@pytest.fixture(scope="session")
def redis_url() -> str:
    return os.environ.get("REDIS_URL", "redis://localhost:6379/0")
