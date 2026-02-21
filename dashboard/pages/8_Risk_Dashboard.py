"""Portfolio risk dashboard page."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.api_client import fetch_var, fetch_var_history

st.header("Portfolio Risk")
st.caption(
    "Historical simulation Value-at-Risk for the reference dairy processor portfolio. "
    "Calculates 1-day and 10-day VaR at 95% and 99% confidence levels."
)

st.info(
    "**Reference portfolio:** Long 10 DC (Class III Milk), Short 5 CSC (Cheese), "
    "Long 3 CB (Butter), Short 2 DY (Dry Whey). "
    "Simulates a dairy processor hedging position."
)

# Load VaR data
try:
    var_data = fetch_var()
except Exception as exc:
    st.error(f"Failed to load VaR data: {exc}")
    st.stop()

if not var_data:
    st.info("No VaR calculation available. Run the risk pipeline to generate results.")
    st.stop()

# Top section: large number displays
st.subheader("Risk Summary")

col1, col2, col3 = st.columns(3)
with col1:
    var_95 = float(var_data.get("var_95_1d", 0))
    st.metric("Value at Risk (95%, 1-day)", f"${abs(var_95):,.0f}")

with col2:
    exposure = float(var_data.get("total_exposure", 0))
    st.metric("Total Exposure", f"${exposure:,.0f}")

with col3:
    portfolio_val = float(var_data.get("portfolio_value", 0))
    st.metric("Portfolio Value", f"${portfolio_val:,.0f}")

# Additional VaR metrics
st.divider()
v1, v2, v3, v4 = st.columns(4)
v1.metric("VaR 95% (1-day)", f"${abs(float(var_data.get('var_95_1d', 0))):,.0f}")
v2.metric("VaR 99% (1-day)", f"${abs(float(var_data.get('var_99_1d', 0))):,.0f}")
v3.metric("VaR 95% (10-day)", f"${abs(float(var_data.get('var_95_10d', 0))):,.0f}")
v4.metric("Worst-case loss", f"${abs(float(var_data.get('worst_case_loss', 0))):,.0f}")

# Position table
st.divider()
st.subheader("Portfolio Positions")

positions = var_data.get("positions", [])
if positions:
    pos_df = pd.DataFrame(positions)
    pos_df["contract_size"] = pos_df["contract_size"].astype(float)
    pos_df["entry_price"] = pos_df["entry_price"].astype(float)
    pos_df["notional"] = pos_df["contracts"] * pos_df["contract_size"] * pos_df["entry_price"]

    st.dataframe(
        pos_df[
            ["commodity_symbol", "position_type", "contracts", "entry_price", "notional"]
        ].style.format({"entry_price": "${:.4f}", "notional": "${:,.0f}"}),
        use_container_width=True,
        hide_index=True,
    )

# VaR time series chart
st.divider()
st.subheader("VaR History (30 days)")

try:
    var_history = fetch_var_history(days_back=30)
except Exception:
    var_history = []

if var_history and len(var_history) >= 3:
    hist_df = pd.DataFrame(var_history)
    hist_df["var_95_1d"] = hist_df["var_95_1d"].astype(float).abs()
    hist_df["var_99_1d"] = hist_df["var_99_1d"].astype(float).abs()
    # Convert timestamps to date strings for clean x-axis labels
    hist_df["date_label"] = pd.to_datetime(hist_df["calculation_date"]).dt.strftime("%Y-%m-%d")

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=hist_df["date_label"],
            y=hist_df["var_95_1d"],
            mode="lines+markers",
            name="VaR 95%",
            line={"color": "#f59e0b"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=hist_df["date_label"],
            y=hist_df["var_99_1d"],
            mode="lines+markers",
            name="VaR 99%",
            line={"color": "#ef4444"},
        )
    )
    fig.update_layout(
        template="plotly_white",
        yaxis_title="Value at Risk ($)",
        xaxis_title="Date",
        xaxis_type="category",
        font={"family": "Inter, sans-serif"},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02},
    )
    st.plotly_chart(fig, use_container_width=True)
elif var_history:
    # Fewer than 3 data points - show as a table instead of a chart
    st.caption(
        f"Only {len(var_history)} calculation(s) available. "
        "Run the risk pipeline daily to build trend history."
    )
    hist_df = pd.DataFrame(var_history)
    for c in ["var_95_1d", "var_99_1d", "var_95_10d", "portfolio_value"]:
        if c in hist_df.columns:
            hist_df[c] = hist_df[c].astype(float)
    display_cols = [
        c
        for c in ["calculation_date", "portfolio_value", "var_95_1d", "var_99_1d", "var_95_10d"]
        if c in hist_df.columns
    ]
    st.dataframe(
        hist_df[display_cols].style.format(
            {
                "portfolio_value": "${:,.0f}",
                "var_95_1d": "${:,.0f}",
                "var_99_1d": "${:,.0f}",
                "var_95_10d": "${:,.0f}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("No VaR history available. Run the risk pipeline to generate results.")

# Risk breakdown
st.divider()
st.subheader("Risk Contribution by Position")

if positions:
    pos_df_chart = pd.DataFrame(positions)
    pos_df_chart["contract_size"] = pos_df_chart["contract_size"].astype(float)
    pos_df_chart["entry_price"] = pos_df_chart["entry_price"].astype(float)
    pos_df_chart["notional"] = (
        pos_df_chart["contracts"] * pos_df_chart["contract_size"] * pos_df_chart["entry_price"]
    )

    fig_pie = go.Figure(
        data=[
            go.Pie(
                labels=pos_df_chart["commodity_symbol"],
                values=pos_df_chart["notional"],
                hole=0.4,
                marker={"colors": ["#3b82f6", "#ef4444", "#10b981", "#f59e0b"]},
            )
        ]
    )
    fig_pie.update_layout(
        template="plotly_white",
        font={"family": "Inter, sans-serif"},
    )
    st.plotly_chart(fig_pie, use_container_width=True)
