"""Data quality monitoring page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_anomalies, fetch_commodities, fetch_ready
from dashboard.components.charts import anomaly_scatter

st.header("Data Quality")
st.caption("System health, anomaly detection and data completeness")

# Service health
st.subheader("Service health")
try:
    ready = fetch_ready()
    c1, c2, c3 = st.columns(3)
    c1.metric("API", ready.get("status", "unknown"))
    c2.metric("Database", ready.get("database", "unknown"))
    c3.metric("Redis", ready.get("redis", "unknown"))
except Exception:
    st.error("API is not reachable. Check that the API container is running.")

st.divider()

# Anomaly detection
st.subheader("Anomaly detection")
st.caption("Prices flagged when z-score exceeds 2 standard deviations from 30-day rolling average")

try:
    commodities = fetch_commodities()
    symbols = ["All"] + [c["symbol"] for c in commodities]
except Exception:
    symbols = ["All"]

selected = st.selectbox("Filter by commodity", symbols, key="anomaly_commodity")
commodity_filter = None if selected == "All" else selected

try:
    anomalies = fetch_anomalies(commodity=commodity_filter, limit=200)
except Exception as exc:
    st.warning(f"Could not load anomaly data: {exc}")
    anomalies = []

if anomalies:
    st.plotly_chart(anomaly_scatter(anomalies), use_container_width=True)

    flagged = [a for a in anomalies if a["is_anomaly"]]

    a1, a2, a3 = st.columns(3)
    a1.metric("Total observations", len(anomalies))
    a2.metric("Flagged anomalies", len(flagged))
    a3.metric(
        "Anomaly rate",
        f"{100 * len(flagged) / len(anomalies):.1f}%" if anomalies else "N/A",
    )

    if flagged:
        with st.expander(f"Flagged records ({len(flagged)})"):
            df = pd.DataFrame(flagged)
            for c in ["settlement_price", "rolling_30d_avg", "z_score"]:
                df[c] = pd.to_numeric(df[c], errors="coerce")
            st.dataframe(df, use_container_width=True)
else:
    st.info("No anomaly data available.")

st.divider()

# Data coverage summary
st.subheader("Data coverage")
try:
    commodities = fetch_commodities()
    coverage = []
    for c in commodities:
        coverage.append(
            {
                "Symbol": c["symbol"],
                "Name": c["name"],
                "Exchange": c["exchange"],
                "Contract months": c["contract_months"],
                "Settlement type": c["settlement_type"],
            }
        )
    st.dataframe(pd.DataFrame(coverage), use_container_width=True)
except Exception:
    st.info("Could not load commodity coverage data.")
