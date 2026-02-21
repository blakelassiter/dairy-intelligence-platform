"""Forward curve visualization page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_commodities, fetch_curve
from dashboard.components.charts import forward_curve_chart

st.header("Forward Curves")
st.caption("Latest interpolated forward curve for each commodity")

try:
    commodities = fetch_commodities()
except Exception as exc:
    st.error(f"Failed to connect to API: {exc}")
    st.stop()

symbols = [c["symbol"] for c in commodities]
names = {c["symbol"]: c["name"] for c in commodities}

col1, col2 = st.columns([1, 3])

with col1:
    dc_index = symbols.index("DC") if "DC" in symbols else 0
    selected = st.selectbox(
        "Commodity",
        symbols,
        index=dc_index,
        format_func=lambda s: f"{s} - {names[s]}",
    )
    method = st.selectbox(
        "Interpolation method",
        [None, "cubic_spline", "pchip"],
        format_func=lambda m: "Any (latest)" if m is None else m,
    )

if selected:
    try:
        curve = fetch_curve(selected, method=method)
    except Exception as exc:
        st.warning(f"No curve data available for {selected}: {exc}")
        st.stop()

    with col2:
        st.plotly_chart(
            forward_curve_chart(
                curve["points"],
                curve["commodity_symbol"],
                curve["as_of_date"],
                curve["interpolation_method"],
            ),
            use_container_width=True,
        )

    # Summary metrics
    points = curve["points"]
    prices = [float(p["interpolated_price"]) for p in points]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("As-of date", curve["as_of_date"])
    m2.metric("Curve points", len(points))
    m3.metric("Knot points", curve["knot_count"])
    m4.metric("Price range", f"{min(prices):.4f} - {max(prices):.4f}")

    # Data table
    with st.expander("Curve data table"):
        df = pd.DataFrame(points)
        df["interpolated_price"] = df["interpolated_price"].astype(float)
        st.dataframe(df, use_container_width=True)
