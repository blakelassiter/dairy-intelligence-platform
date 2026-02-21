"""Cold storage inventory analysis page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_cold_storage
from dashboard.components.charts import cold_storage_chart, cold_storage_yoy_chart

st.header("Cold Storage Inventory")
st.caption(
    "USDA cold storage reports track dairy inventory levels. "
    "Rising cheese inventory precedes price drops. "
    "Falling inventory precedes rallies. "
    "This is a leading indicator for dairy procurement timing."
)

try:
    data = fetch_cold_storage()
except Exception as exc:
    st.error(f"Failed to load cold storage data: {exc}")
    st.stop()

if not data:
    st.info("No cold storage data available.")
    st.stop()

df = pd.DataFrame(data)

# ── Trend indicators ─────────────────────────────────────────────────────
latest_date = df["report_date"].max()
latest = df[df["report_date"] == latest_date]

st.subheader("Current Trends")
cols = st.columns(len(latest))
for i, (_, row) in enumerate(latest.iterrows()):
    trend = row["trend"]
    trend_icon = {"building": "UP", "drawing": "DOWN", "stable": "FLAT"}.get(trend, trend)
    cols[i].metric(
        row["commodity_desc"],
        f"{row['stocks_lbs'] / 1_000_000:,.0f}M lbs",
        delta=f"{trend_icon}",
        delta_color="inverse" if trend == "building" else "normal",
    )

# MoM and YoY summary for each commodity
for _, row in latest.iterrows():
    mom = row.get("mom_change_pct")
    yoy = row.get("yoy_change_pct")
    vs_avg = row.get("vs_seasonal_avg_pct")
    parts = []
    if mom is not None:
        parts.append(f"MoM: {mom}%")
    if yoy is not None:
        parts.append(f"YoY: {yoy}%")
    if vs_avg is not None:
        parts.append(f"vs seasonal avg: {vs_avg}%")
    if parts:
        st.caption(f"**{row['commodity_desc']}**: {' | '.join(parts)}")

# ── Inventory levels chart ───────────────────────────────────────────────
st.divider()
st.subheader("Inventory Levels Over Time")
st.plotly_chart(cold_storage_chart(data), use_container_width=True)

# ── Year-over-year comparison ────────────────────────────────────────────
st.subheader("Year-over-Year Comparison")
st.plotly_chart(cold_storage_yoy_chart(data), use_container_width=True)

# ── Data table ───────────────────────────────────────────────────────────
with st.expander("Cold storage data"):
    display_df = df.copy()
    display_df["stocks_lbs"] = display_df["stocks_lbs"].apply(lambda x: f"{x:,.0f}")
    st.dataframe(display_df, use_container_width=True)
