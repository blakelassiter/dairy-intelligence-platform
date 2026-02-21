"""Historical forward curve comparison page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_commodities, fetch_curve_history
from dashboard.components.charts import multi_curve_chart

st.header("Historical Comparison")
st.caption("Compare forward curves across different dates")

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
        key="hist_commodity",
    )
    days_back = st.slider(
        "Days between snapshots",
        min_value=7,
        max_value=90,
        value=30,
        step=7,
    )

if selected:
    try:
        curves = fetch_curve_history(selected, days_back=days_back)
    except Exception as exc:
        st.warning(f"No historical data for {selected}: {exc}")
        st.stop()

    if not curves:
        st.info("No historical curves found for this commodity.")
        st.stop()

    with col2:
        st.plotly_chart(
            multi_curve_chart(curves, selected),
            use_container_width=True,
        )

    # Snapshot summary
    st.subheader("Snapshot details")
    rows = []
    for c in curves:
        prices = [float(p["interpolated_price"]) for p in c["points"]]
        rows.append(
            {
                "as_of_date": c["as_of_date"],
                "method": c["interpolation_method"],
                "points": len(c["points"]),
                "knot_points": c["knot_count"],
                "min_price": f"{min(prices):.4f}",
                "max_price": f"{max(prices):.4f}",
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True)
