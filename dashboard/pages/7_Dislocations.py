"""Market dislocation scanner page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_dislocations

st.header("Market Dislocations")
st.caption(
    "Monitors price relationships between related instruments and flags "
    "when spreads deviate beyond 2 standard deviations from historical norms."
)

# Filters
col_f1, col_f2 = st.columns(2)
with col_f1:
    commodity_filter = st.selectbox(
        "Filter by instrument",
        [None, "DC", "GDK", "CSC", "BLK", "CB", "DY"],
        format_func=lambda x: "All" if x is None else x,
    )
with col_f2:
    min_z = st.slider("Min |z-score|", min_value=2.0, max_value=5.0, value=2.0, step=0.1)

try:
    dislocations = fetch_dislocations(min_z_score=min_z, commodity=commodity_filter)
except Exception as exc:
    st.error(f"Failed to load dislocations: {exc}")
    st.stop()

if not dislocations:
    st.info("No active dislocations detected. Markets are within normal spread ranges.")
    st.stop()

# Summary metrics
total_dislocations = len(dislocations)
max_z = max(abs(float(d.get("z_score", 0))) for d in dislocations)
total_value = sum(float(d.get("estimated_value_per_unit", 0)) for d in dislocations)

m1, m2, m3 = st.columns(3)
m1.metric("Active dislocations", total_dislocations)
m2.metric("Highest |z-score|", f"{max_z:.1f}")
m3.metric("Total est. value", f"${total_value:,.0f}")

st.divider()

# Dislocation table with visual indicators
df = pd.DataFrame(dislocations)

if not df.empty:
    df["z_score"] = df["z_score"].astype(float)
    df["current_spread"] = df["current_spread"].astype(float)
    df["historical_avg_spread"] = df["historical_avg_spread"].astype(float)
    df["estimated_value_per_unit"] = df["estimated_value_per_unit"].astype(float)

    # Display table
    display_cols = [
        "spread_name",
        "detection_date",
        "instrument_a",
        "instrument_b",
        "current_spread",
        "historical_avg_spread",
        "z_score",
        "estimated_value_per_unit",
        "suggested_action",
    ]

    try:
        styled = (
            df[display_cols]
            .style.background_gradient(subset=["z_score"], cmap="RdYlGn_r", vmin=-4, vmax=4)
            .format(
                {
                    "current_spread": "${:.4f}",
                    "historical_avg_spread": "${:.4f}",
                    "z_score": "{:.2f}",
                    "estimated_value_per_unit": "${:,.0f}",
                }
            )
        )
    except ImportError:
        styled = df[display_cols]

    st.dataframe(
        styled,
        use_container_width=True,
        hide_index=True,
    )

    # Spread comparison chart
    st.subheader("Spread: current vs. historical average")
    chart_data = df[["spread_name", "current_spread", "historical_avg_spread"]].copy()
    chart_data = chart_data.set_index("spread_name")
    st.bar_chart(chart_data)
