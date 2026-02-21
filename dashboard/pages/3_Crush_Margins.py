"""Crush margin analysis page."""

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_basis, fetch_crush_margins
from dashboard.components.charts import crush_margin_chart

st.header("Crush Margins")
st.caption(
    "Dairy crush margin: (cheese x 10.0 + whey x 5.8) - milk. "
    "Positive margin means processing is profitable."
)

# Time range selector
range_option = st.radio(
    "Time range",
    ["Last 90 days", "Last 12 months", "All history"],
    index=1,
    horizontal=True,
)

today = date.today()
if range_option == "Last 90 days":
    start_date = (today - timedelta(days=90)).isoformat()
elif range_option == "Last 12 months":
    start_date = (today - timedelta(days=365)).isoformat()
else:
    start_date = None

try:
    margins = fetch_crush_margins(start_date=start_date)
except Exception as exc:
    st.error(f"Failed to load crush margins: {exc}")
    st.stop()

if not margins:
    st.info("No crush margin data available.")
    st.stop()

# Chart
st.plotly_chart(crush_margin_chart(margins), use_container_width=True)

# Summary stats
df = pd.DataFrame(margins)
df["crush_margin"] = df["crush_margin"].astype(float)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Records", len(df))
col2.metric("Avg margin", f"${df['crush_margin'].mean():.2f}")
col3.metric("Max margin", f"${df['crush_margin'].max():.2f}")
col4.metric("Min margin", f"${df['crush_margin'].min():.2f}")

with st.expander("Crush margin data"):
    for c in ["crush_margin", "milk_price_cwt", "cheese_price_lb", "whey_price_lb"]:
        df[c] = df[c].astype(float)
    st.dataframe(df, use_container_width=True)

# Basis section
st.divider()
st.subheader("Basis Analysis")
st.caption("Basis = front-month futures (spot proxy) - deferred. Rolling 30-day statistics.")

basis_commodity = st.selectbox("Commodity for basis", ["DC", "CSC", "GDK", "CB", "DY"])

try:
    basis_data = fetch_basis(basis_commodity)
except Exception as exc:
    st.warning(f"No basis data for {basis_commodity}: {exc}")
    basis_data = []

if basis_data:
    bdf = pd.DataFrame(basis_data)
    bdf["basis"] = bdf["basis"].astype(float)
    bdf["spot_proxy_price"] = bdf["spot_proxy_price"].astype(float)

    b1, b2, b3 = st.columns(3)
    b1.metric("Records", len(bdf))
    b2.metric("Avg basis", f"{bdf['basis'].mean():.4f}")
    b3.metric("Basis std", f"{bdf['basis'].std():.4f}")

    with st.expander("Basis data"):
        st.dataframe(bdf, use_container_width=True)
else:
    st.info("No basis data available for this commodity.")
