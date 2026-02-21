"""Cross-market intelligence dashboard page."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.api_client import fetch_correlations, fetch_market_drivers

st.header("Market Drivers")
st.caption(
    "Cross-market intelligence: lead-lag relationships between feed costs, "
    "cold storage inventory, spot prices and dairy futures."
)

# ── Section 1: Driver Summary Cards ─────────────────────────────────────

try:
    drivers = fetch_market_drivers()
except Exception as exc:
    st.error(f"Failed to load market drivers: {exc}")
    st.stop()

if not drivers:
    st.info("No market driver data available. Run dbt models to generate correlations.")
    st.stop()

BIAS_COLORS = {"bullish": "#10b981", "bearish": "#ef4444", "neutral": "#6b7280"}

st.subheader("Driver Summary")

# 2-column grid of driver cards
for i in range(0, len(drivers), 2):
    cols = st.columns(2)
    for j, col in enumerate(cols):
        idx = i + j
        if idx >= len(drivers):
            break
        d = drivers[idx]
        bias = d["directional_bias"]
        color = BIAS_COLORS.get(bias, "#6b7280")
        corr_val = float(d["correlation"])
        abs_corr = abs(corr_val)

        if abs_corr >= 0.7:
            strength = "Strong"
        elif abs_corr >= 0.4:
            strength = "Moderate"
        else:
            strength = "Weak"

        with col, st.container(border=True):
            header_col, badge_col = st.columns([3, 1])
            with header_col:
                st.markdown(f"**{d['driver']}** &rarr; {d['affected_instrument']}")
            with badge_col:
                st.markdown(
                    f'<div style="background-color:{color};color:white;'
                    f"padding:4px 12px;border-radius:4px;text-align:center;"
                    f'font-weight:bold;font-size:0.85em">'
                    f"{bias.upper()}</div>",
                    unsafe_allow_html=True,
                )

            mc1, mc2, mc3 = st.columns(3)
            mc1.metric("Correlation", f"{corr_val:.2f}")
            mc2.metric("Strength", strength)
            mc3.metric("Trend", f"{d['indicator_trend_pct']}%")

            st.caption(d["intelligence_summary"])

st.divider()

# ── Section 2: Correlation Heatmap ──────────────────────────────────────

st.subheader("Correlation Heatmap")

try:
    correlations = fetch_correlations()
except Exception as exc:
    st.warning(f"Failed to load correlations: {exc}")
    correlations = []

if correlations:
    df_corr = pd.DataFrame(correlations)
    df_corr["correlation"] = df_corr["correlation"].astype(float)
    df_corr["lag_offset"] = df_corr["lag_offset"].astype(int)

    # Human-readable relationship names
    name_map = {
        "corn_price_vs_class_iii": "Corn vs Class III",
        "soybean_meal_vs_class_iii": "Soy Meal vs Class III",
        "feed_cost_index_vs_class_iii": "Feed Cost vs Class III",
        "cheese_inventory_vs_cheese_futures": "Cheese Inv vs CSC",
        "butter_inventory_vs_butter_futures": "Butter Inv vs CB",
        "ndpsr_cheese_spot_vs_cheese_futures": "NDPSR Cheese vs CSC",
    }
    df_corr["display_name"] = df_corr["relationship"].map(name_map).fillna(df_corr["relationship"])

    # Pivot for heatmap: rows = relationships, columns = lag offsets
    pivot = df_corr.pivot(index="display_name", columns="lag_offset", values="correlation")
    pivot = pivot.reindex(columns=sorted(pivot.columns))

    fig_heatmap = go.Figure(
        data=go.Heatmap(
            z=pivot.values,
            x=[f"{c}mo" for c in pivot.columns],
            y=pivot.index.tolist(),
            colorscale="RdBu",
            zmid=0,
            zmin=-1,
            zmax=1,
            text=[[f"{v:.2f}" if pd.notna(v) else "" for v in row] for row in pivot.values],
            texttemplate="%{text}",
            textfont={"size": 12},
            hovertemplate="Relationship: %{y}<br>Lag: %{x}<br>Correlation: %{z:.3f}<extra></extra>",
        )
    )
    fig_heatmap.update_layout(
        xaxis_title="Lead Time (months)",
        yaxis_title="",
        height=350,
        margin=dict(l=10, r=10, t=10, b=40),
    )
    st.plotly_chart(fig_heatmap, use_container_width=True)

    # Optimal lag caption
    optimal = df_corr[df_corr["is_optimal_lag"] == True]  # noqa: E712
    if not optimal.empty:
        parts = []
        for _, row in optimal.iterrows():
            label = f"{row['display_name']}: {row['lag_offset']}mo"
            parts.append(f"{label} (r={row['correlation']:.2f})")
        st.caption("Optimal lags: " + " | ".join(parts))

st.divider()

# ── Section 3: Lead-Lag Scatter Metrics ─────────────────────────────────

st.subheader("Top Correlations")

# Sort drivers by absolute correlation strength
sorted_drivers = sorted(drivers, key=lambda d: abs(float(d["correlation"])), reverse=True)
top_3 = sorted_drivers[:3]

if top_3:
    cols = st.columns(len(top_3))
    for col, d in zip(cols, top_3, strict=True):
        corr_val = float(d["correlation"])
        abs_corr = abs(corr_val)
        with col, st.container(border=True):
            st.markdown(f"**{d['driver']}**")
            if abs_corr >= 0.3:
                r_squared = corr_val**2
                st.metric("R-squared", f"{r_squared:.3f}")
                st.metric("Current Trend", f"{d['indicator_trend_pct']}%")
                bias = d["directional_bias"]
                color = BIAS_COLORS.get(bias, "#6b7280")
                st.markdown(
                    f'<span style="color:{color};font-weight:bold">{bias.upper()}</span>',
                    unsafe_allow_html=True,
                )
            else:
                st.info("Correlation too weak for directional signal.")

st.divider()

# ── Section 4: Price Cascade Timeline ───────────────────────────────────

st.subheader("Price Cascade")
st.caption("Causal chain from input costs to futures prices.")

nodes = ["Feed Costs", "Production Costs", "Cold Storage", "NDPSR Spot", "Futures"]
timing_labels = ["0-1mo", "1-2mo", "0-1mo", "0-1mo"]

cascade_parts: list[str] = []
for i, node in enumerate(nodes):
    cascade_parts.append(
        f'<div style="text-align:center;padding:6px 12px;border:1px solid #cbd5e1;'
        f'border-radius:6px;font-weight:bold;font-size:13px">{node}</div>'
    )
    if i < len(timing_labels):
        cascade_parts.append(
            f'<div style="text-align:center;color:#64748b;font-size:11px;padding:0 4px">'
            f"&#8594; {timing_labels[i]}</div>"
        )

st.markdown(
    '<div style="display:flex;align-items:center;justify-content:center;'
    'gap:4px;flex-wrap:wrap;padding:16px 0">' + "".join(cascade_parts) + "</div>",
    unsafe_allow_html=True,
)

st.divider()

# ── Expandable raw data table ───────────────────────────────────────────

with st.expander("Raw correlation data"):
    if correlations:
        df_raw = pd.DataFrame(correlations)
        df_raw["correlation"] = df_raw["correlation"].astype(float)
        st.dataframe(df_raw, use_container_width=True)
    else:
        st.info("No correlation data available.")
