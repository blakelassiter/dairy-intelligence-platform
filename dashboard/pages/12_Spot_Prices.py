"""NDPSR dairy spot prices, FMMO class prices and basis analysis page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_ndpsr_basis, fetch_ndpsr_prices
from dashboard.components.charts import (
    ndpsr_basis_chart,
    ndpsr_basis_distribution,
    ndpsr_spot_chart,
)

st.header("NDPSR Spot Prices and FMMO Class Prices")
st.caption(
    "The National Dairy Products Sales Report publishes weekly weighted "
    "average prices for butter, block cheese, barrel cheese, dry whey "
    "and nonfat dry milk. These spot prices are used to calculate FMMO "
    "minimum prices and are the settlement reference for CME dairy "
    "futures. Monthly Class III and Class IV prices from FMMO "
    "announcements complete the benchmark set for all 7 CME dairy "
    "instruments."
)

# ---- Spot prices ----
try:
    spot_data = fetch_ndpsr_prices()
except Exception as exc:
    st.error(f"Failed to load spot/class prices: {exc}")
    st.stop()

if not spot_data:
    st.info("No spot/class price data available.")
    st.stop()

spot_df = pd.DataFrame(spot_data)

# Latest prices summary - split weekly NDPSR and monthly FMMO
latest_date = spot_df["report_date"].max()
latest = spot_df[spot_df["report_date"] == latest_date]

# If fewer than 7 products at latest date, also show the latest
# monthly records that may have a different date
all_symbols = spot_df["commodity_symbol"].unique()
latest_per_product = spot_df.sort_values("report_date", ascending=False).drop_duplicates(
    subset=["commodity_symbol"]
)

st.subheader("Latest Prices")
# Use two rows of columns for 7 products
top_row = st.columns(4)
bottom_row = st.columns(3)
cols = top_row + bottom_row

for i, (_, row) in enumerate(latest_per_product.iterrows()):
    if i >= len(cols):
        break
    pop = row.get("pop_change_pct")
    delta_str = f"{float(pop):+.2f}%" if pop is not None else None
    price = float(row["spot_price"])
    # Format $/lb with 4 decimals, $/cwt with 2 decimals
    name = row["commodity_name"]
    symbol = row["commodity_symbol"]
    price_str = f"${price:.2f}/cwt" if symbol in ("DC", "GDK") else f"${price:.4f}/lb"
    cols[i].metric(name, price_str, delta=delta_str)

# Spot price chart
st.divider()
st.subheader("Prices Over Time")
st.plotly_chart(ndpsr_spot_chart(spot_data), use_container_width=True)

# ---- Basis analysis ----
st.divider()
st.subheader("Spot vs Futures Basis")
st.caption(
    "Basis = spot/benchmark price minus CME front-month futures settlement. "
    "Positive basis means spot is above futures. Negative means spot is "
    "below. Tracking basis helps procurement managers understand how much "
    "slippage to expect between hedge price and realized price."
)

try:
    basis_data = fetch_ndpsr_basis()
except Exception as exc:
    st.warning(f"Basis data unavailable: {exc}")
    basis_data = []

if basis_data:
    basis_cols = st.columns(2)
    with basis_cols[0]:
        st.plotly_chart(ndpsr_basis_chart(basis_data), use_container_width=True)
    with basis_cols[1]:
        st.plotly_chart(
            ndpsr_basis_distribution(basis_data),
            use_container_width=True,
        )

    # Latest basis summary
    basis_df = pd.DataFrame(basis_data)
    latest_basis_date = basis_df["report_date"].max()
    latest_basis = basis_df[basis_df["report_date"] == latest_basis_date]

    for _, row in latest_basis.iterrows():
        avg = row.get("rolling_basis_avg")
        parts = [f"Basis: ${float(row['basis']):.4f}"]
        if avg is not None:
            parts.append(f"Rolling avg: ${float(avg):.4f}")
        st.caption(f"**{row['commodity_symbol']}**: {' | '.join(parts)}")
else:
    st.info("Basis data requires both spot/class prices and CME futures settlements to be loaded.")

# ---- Data tables ----
with st.expander("Price data"):
    st.dataframe(spot_df, use_container_width=True)

if basis_data:
    with st.expander("Basis data"):
        st.dataframe(pd.DataFrame(basis_data), use_container_width=True)
