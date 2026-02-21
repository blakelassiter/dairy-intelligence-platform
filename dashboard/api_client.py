"""HTTP client for the Dairy Intelligence Platform API."""

import os

import httpx
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:8001")
_TIMEOUT = 10.0


@st.cache_data(ttl=30)
def fetch_commodities() -> list[dict]:
    resp = httpx.get(f"{API_URL}/commodities", timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=15)
def fetch_curve(commodity: str, method: str | None = None) -> dict:
    params = {}
    if method:
        params["method"] = method
    resp = httpx.get(f"{API_URL}/curves/{commodity}", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=15)
def fetch_curve_history(
    commodity: str,
    dates: str | None = None,
    days_back: int = 30,
) -> list[dict]:
    params: dict = {"days_back": days_back}
    if dates:
        params["dates"] = dates
    resp = httpx.get(f"{API_URL}/curves/{commodity}/history", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_settlements(
    commodity: str,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 500,
) -> list[dict]:
    params: dict = {"limit": limit}
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    resp = httpx.get(f"{API_URL}/settlements/{commodity}", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_crush_margins(
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict]:
    params: dict = {}
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    resp = httpx.get(f"{API_URL}/margins/crush", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_basis(
    commodity: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict]:
    params: dict = {}
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    resp = httpx.get(f"{API_URL}/margins/basis/{commodity}", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_seasonality(commodity: str) -> list[dict]:
    resp = httpx.get(f"{API_URL}/analytics/seasonality/{commodity}", timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_anomalies(commodity: str | None = None, limit: int = 100) -> list[dict]:
    params: dict = {"limit": limit}
    if commodity:
        params["commodity"] = commodity
    resp = httpx.get(f"{API_URL}/analytics/anomalies", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_feed_costs(
    commodity: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict]:
    params: dict = {}
    if commodity:
        params["commodity"] = commodity
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    resp = httpx.get(f"{API_URL}/analytics/feed-costs", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_feed_cost_index() -> list[dict]:
    resp = httpx.get(f"{API_URL}/analytics/feed-costs/index", timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=60)
def fetch_cold_storage(
    commodity: str | None = None,
    limit: int = 500,
) -> list[dict]:
    params: dict = {"limit": limit}
    if commodity:
        params["commodity"] = commodity
    resp = httpx.get(f"{API_URL}/analytics/cold-storage", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=60)
def fetch_ndpsr_prices(
    commodity: str | None = None,
    limit: int = 500,
) -> list[dict]:
    params: dict = {"limit": limit}
    if commodity:
        params["commodity"] = commodity
    resp = httpx.get(
        f"{API_URL}/analytics/ndpsr",
        params=params,
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=60)
def fetch_ndpsr_basis(
    commodity: str | None = None,
    limit: int = 500,
) -> list[dict]:
    params: dict = {"limit": limit}
    if commodity:
        params["commodity"] = commodity
    resp = httpx.get(
        f"{API_URL}/analytics/ndpsr/basis",
        params=params,
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=15)
def fetch_trade_signals(
    commodity: str | None = None,
    direction: str | None = None,
) -> list[dict]:
    params: dict = {}
    if commodity:
        params["commodity"] = commodity
    if direction:
        params["direction"] = direction
    resp = httpx.get(f"{API_URL}/signals/trade", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=15)
def fetch_dislocations(
    min_z_score: float = 2.0,
    commodity: str | None = None,
) -> list[dict]:
    params: dict = {"min_z_score": min_z_score}
    if commodity:
        params["commodity"] = commodity
    resp = httpx.get(f"{API_URL}/signals/dislocations", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_var() -> dict | None:
    """Fetch latest VaR. Returns None when no VaR data has been calculated."""
    resp = httpx.get(f"{API_URL}/risk/var", timeout=_TIMEOUT)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def fetch_var_history(days_back: int = 30) -> list[dict]:
    resp = httpx.get(
        f"{API_URL}/risk/var/history", params={"days_back": days_back}, timeout=_TIMEOUT
    )
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=15)
def fetch_pricing_scenarios(product: str | None = None) -> list[dict]:
    params: dict = {}
    if product:
        params["product"] = product
    resp = httpx.get(f"{API_URL}/pricing/scenarios", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def calculate_pricing(
    product: str,
    target_margin_pct: float,
    processing_cost_per_lb: float,
    volume_lbs: int,
) -> dict:
    body = {
        "product": product,
        "target_margin_pct": target_margin_pct,
        "processing_cost_per_lb": processing_cost_per_lb,
        "volume_lbs": volume_lbs,
    }
    resp = httpx.post(f"{API_URL}/pricing/calculate", json=body, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=120)
def fetch_market_drivers() -> list[dict]:
    resp = httpx.get(f"{API_URL}/analytics/market-drivers", timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=120)
def fetch_correlations(relationship: str | None = None) -> list[dict]:
    params: dict = {}
    if relationship:
        params["relationship"] = relationship
    resp = httpx.get(f"{API_URL}/analytics/correlations", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=60)
def fetch_cot_summary() -> list[dict]:
    resp = httpx.get(f"{API_URL}/analytics/cot", timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=60)
def fetch_cot_history(commodity: str, limit: int = 104) -> list[dict]:
    resp = httpx.get(
        f"{API_URL}/analytics/cot/{commodity}",
        params={"limit": limit},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=120)
def fetch_backtest_summary(
    commodity: str | None = None,
) -> list[dict]:
    params: dict = {}
    if commodity:
        params["commodity"] = commodity
    resp = httpx.get(f"{API_URL}/analytics/backtest", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=120)
def fetch_backtest_detail(
    commodity: str,
    model_variant: str | None = None,
    limit: int = 1000,
) -> list[dict]:
    params: dict = {"limit": limit}
    if model_variant:
        params["model_variant"] = model_variant
    resp = httpx.get(
        f"{API_URL}/analytics/backtest/{commodity}",
        params=params,
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_health() -> dict:
    resp = httpx.get(f"{API_URL}/health", timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def fetch_ready() -> dict:
    resp = httpx.get(f"{API_URL}/ready", timeout=_TIMEOUT)
    return resp.json()


def fetch_source_status() -> dict[str, dict] | None:
    """Fetch per-source live/seed status. Returns None if API is unreachable."""
    try:
        resp = httpx.get(f"{API_URL}/health/sources", timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


# ── Landing-page fetchers (longer TTLs, built-in error handling) ────────


@st.cache_data(ttl=60)
def landing_fetch_settlements(commodity: str, limit: int = 30) -> list[dict]:
    """Fetch recent settlements for a commodity. Returns [] on failure."""
    try:
        resp = httpx.get(
            f"{API_URL}/settlements/{commodity}",
            params={"limit": limit},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=60)
def landing_fetch_signals() -> list[dict]:
    """Fetch all active trade signals. Returns [] on failure."""
    try:
        resp = httpx.get(f"{API_URL}/signals/trade", timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=60)
def landing_fetch_dislocations() -> list[dict]:
    """Fetch active dislocations (|z| >= 2). Returns [] on failure."""
    try:
        resp = httpx.get(
            f"{API_URL}/signals/dislocations",
            params={"min_z_score": 2.0},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=300)
def landing_fetch_var() -> dict | None:
    """Fetch latest portfolio VaR. Returns None on failure."""
    try:
        resp = httpx.get(f"{API_URL}/risk/var", timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


@st.cache_data(ttl=300)
def landing_fetch_crush_margins(start_date: str | None = None) -> list[dict]:
    """Fetch crush margins with optional date filter. Returns [] on failure."""
    try:
        params: dict = {}
        if start_date:
            params["start_date"] = start_date
        resp = httpx.get(f"{API_URL}/margins/crush", params=params, timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=120)
def landing_fetch_curve(commodity: str) -> dict | None:
    """Fetch latest forward curve for a commodity. Returns None on failure."""
    try:
        resp = httpx.get(f"{API_URL}/curves/{commodity}", timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


@st.cache_data(ttl=120)
def landing_fetch_market_drivers() -> list[dict]:
    """Fetch market drivers for the landing page. Returns [] on failure."""
    try:
        resp = httpx.get(f"{API_URL}/analytics/market-drivers", timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=300)
def landing_fetch_feed_cost_index() -> list[dict]:
    """Fetch feed cost index for the landing page. Returns [] on failure."""
    try:
        resp = httpx.get(f"{API_URL}/analytics/feed-costs/index", timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=300)
def landing_fetch_cold_storage() -> list[dict]:
    """Fetch cold storage data for the landing page. Returns [] on failure."""
    try:
        resp = httpx.get(
            f"{API_URL}/analytics/cold-storage",
            params={"limit": 500},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []
