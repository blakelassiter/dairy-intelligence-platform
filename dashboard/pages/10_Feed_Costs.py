"""Feed cost analysis page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_feed_cost_index, fetch_feed_costs
from dashboard.components.charts import feed_cost_breakdown_chart, feed_cost_index_chart

st.header("Feed Costs")
st.caption(
    "Feed costs (corn + soybean meal) represent roughly 60% of dairy production costs. "
    "Rising feed costs eventually flow into higher milk prices, making this a leading "
    "indicator for dairy procurement timing."
)

# ── Feed cost index ──────────────────────────────────────────────────────
try:
    index_data = fetch_feed_cost_index()
except Exception as exc:
    st.error(f"Failed to load feed cost index: {exc}")
    index_data = []

if index_data:
    # Current status metrics
    latest = index_data[0]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Corn ($/bu)", f"${latest['corn_per_bushel']}")
    col2.metric("Soybean meal ($/st)", f"${latest['meal_per_short_ton']}")
    col3.metric("Feed cost/cow/mo", f"${latest['monthly_feed_cost_per_cow']}")

    regime = latest["cost_regime"]
    regime_colors = {"elevated": "red", "normal": "green", "depressed": "blue"}
    col4.metric("Cost regime", regime.upper())

    if latest.get("mom_change_pct") is not None:
        st.caption(
            f"Month-over-month: {latest['mom_change_pct']}% | "
            f"Year-over-year: {latest.get('yoy_change_pct', 'N/A')}%"
        )

    # Feed cost index chart
    st.plotly_chart(feed_cost_index_chart(index_data), use_container_width=True)

    # Component breakdown chart
    st.plotly_chart(feed_cost_breakdown_chart(index_data), use_container_width=True)

    with st.expander("Feed cost index data"):
        idf = pd.DataFrame(index_data)
        for c in ["corn_per_bushel", "meal_per_short_ton", "monthly_feed_cost_per_cow"]:
            idf[c] = idf[c].astype(float)
        st.dataframe(idf, use_container_width=True)
else:
    st.info("No feed cost index data available.")

# ── Individual commodity prices ──────────────────────────────────────────
st.divider()
st.subheader("Individual Feed Commodity Prices")

commodity_filter = st.selectbox(
    "Commodity",
    ["All", "corn", "soybeans", "soybean_meal"],
    format_func=lambda x: x.replace("_", " ").title(),
)

try:
    feed_data = fetch_feed_costs(
        commodity=commodity_filter if commodity_filter != "All" else None,
    )
except Exception as exc:
    st.warning(f"Failed to load feed cost data: {exc}")
    feed_data = []

if feed_data:
    df = pd.DataFrame(feed_data)
    df["price_per_metric_ton"] = df["price_per_metric_ton"].astype(float)

    fc1, fc2 = st.columns(2)
    fc1.metric("Records", len(df))
    fc2.metric("Commodities", df["commodity"].nunique())

    with st.expander("Feed cost price data"):
        st.dataframe(df, use_container_width=True)
else:
    st.info("No feed cost data available for this selection.")
