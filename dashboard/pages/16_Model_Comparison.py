"""Signal model comparison and backtesting page."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.api_client import (
    fetch_backtest_detail,
    fetch_backtest_summary,
    fetch_source_status,
)

st.header("Model Comparison")
st.caption(
    "Three-way backtest comparing signal model variants. Measures the "
    "marginal value of each intelligence layer: market drivers and "
    "institutional positioning."
)

# ── Load data ─────────────────────────────────────────────────────────────

try:
    summary_data = fetch_backtest_summary()
except Exception as exc:
    st.error(f"Failed to load backtest summary: {exc}")
    st.stop()

if not summary_data:
    st.info("No backtest data available. Run dbt models to generate results.")
    st.stop()

df_summary = pd.DataFrame(summary_data)

# Parse numeric columns
numeric_cols = [
    "avg_confidence",
    "hit_rate_1d",
    "hit_rate_5d",
    "hit_rate_20d",
    "avg_return_on_hit",
    "avg_return_on_miss",
    "sharpe_analog",
    "improvement_vs_base_1d",
    "improvement_vs_base_5d",
    "improvement_vs_base_20d",
]
for col in numeric_cols:
    if col in df_summary.columns:
        df_summary[col] = pd.to_numeric(df_summary[col], errors="coerce")

df_overall = df_summary[df_summary["commodity_symbol"] == "ALL"].copy()
df_per_commodity = df_summary[df_summary["commodity_symbol"] != "ALL"].copy()

VARIANT_COLORS = {
    "3-condition": "#64748b",
    "4-condition": "#0ea5e9",
    "5-condition": "#10b981",
}
VARIANT_ORDER = ["3-condition", "4-condition", "5-condition"]

# ── Section 1: Model Performance Summary ──────────────────────────────────

st.subheader("Model Performance Summary")

if not df_overall.empty:
    display_df = df_overall[
        [
            "model_variant",
            "total_signals",
            "hit_rate_1d",
            "hit_rate_5d",
            "hit_rate_20d",
            "avg_confidence",
            "sharpe_analog",
            "improvement_vs_base_5d",
        ]
    ].copy()
    display_df = display_df.set_index("model_variant").reindex(VARIANT_ORDER)

    # Format for display
    fmt_df = pd.DataFrame(index=display_df.index)
    fmt_df["Signals"] = display_df["total_signals"].astype(int)
    fmt_df["Hit Rate 1d"] = display_df["hit_rate_1d"].apply(
        lambda v: f"{v * 100:.1f}%" if pd.notna(v) else "-"
    )
    fmt_df["Hit Rate 5d"] = display_df["hit_rate_5d"].apply(
        lambda v: f"{v * 100:.1f}%" if pd.notna(v) else "-"
    )
    fmt_df["Hit Rate 20d"] = display_df["hit_rate_20d"].apply(
        lambda v: f"{v * 100:.1f}%" if pd.notna(v) else "-"
    )
    fmt_df["Avg Confidence"] = display_df["avg_confidence"].apply(
        lambda v: f"{v:.3f}" if pd.notna(v) else "-"
    )
    fmt_df["Sharpe Analog"] = display_df["sharpe_analog"].apply(
        lambda v: f"{v:.3f}" if pd.notna(v) else "-"
    )
    fmt_df["Delta vs Base (5d)"] = display_df["improvement_vs_base_5d"].apply(
        lambda v: f"{v * 100:+.1f} pp" if pd.notna(v) and v != 0 else "-"
    )
    fmt_df.index.name = "Model Variant"
    st.dataframe(fmt_df, use_container_width=True)

st.divider()

# ── Section 2: Hit Rate by Horizon (hero chart) ──────────────────────────

st.subheader("Hit Rate by Horizon")

if not df_overall.empty:
    fig_hero = go.Figure()
    for variant in VARIANT_ORDER:
        row = df_overall[df_overall["model_variant"] == variant]
        if row.empty:
            continue
        r = row.iloc[0]
        rates = [
            r["hit_rate_1d"] * 100 if pd.notna(r["hit_rate_1d"]) else 0,
            r["hit_rate_5d"] * 100 if pd.notna(r["hit_rate_5d"]) else 0,
            r["hit_rate_20d"] * 100 if pd.notna(r["hit_rate_20d"]) else 0,
        ]
        fig_hero.add_trace(
            go.Bar(
                name=variant,
                x=["1-day", "5-day", "20-day"],
                y=rates,
                marker_color=VARIANT_COLORS[variant],
                text=[f"{v:.1f}%" for v in rates],
                textposition="outside",
            )
        )

    fig_hero.add_hline(y=50, line_dash="dash", line_color="#94a3b8", annotation_text="Random (50%)")
    fig_hero.update_layout(
        barmode="group",
        xaxis_title="Forecast Horizon",
        yaxis_title="Hit Rate (%)",
        yaxis_range=[0, 100],
        height=400,
        margin=dict(l=10, r=10, t=10, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    st.plotly_chart(fig_hero, use_container_width=True)

st.divider()

# ── Section 3: Performance by Commodity ───────────────────────────────────

st.subheader("Performance by Commodity")

horizon_select = st.selectbox(
    "Horizon",
    ["1d", "5d", "20d"],
    index=1,
    format_func=lambda x: {"1d": "1-day", "5d": "5-day", "20d": "20-day"}[x],
)

hit_col = f"hit_rate_{horizon_select}"

if not df_per_commodity.empty and hit_col in df_per_commodity.columns:
    pivot = df_per_commodity.pivot(
        index="commodity_symbol",
        columns="model_variant",
        values=hit_col,
    )
    # Reorder columns
    pivot = pivot.reindex(columns=VARIANT_ORDER)
    pivot = pivot.sort_index()

    # Heatmap
    fig_heatmap = go.Figure(
        data=go.Heatmap(
            z=(pivot.values * 100),
            x=[v for v in pivot.columns],
            y=pivot.index.tolist(),
            colorscale=[
                [0, "#ef4444"],
                [0.5, "#fef08a"],
                [1, "#10b981"],
            ],
            zmin=30,
            zmax=80,
            text=[[f"{v * 100:.1f}%" if pd.notna(v) else "-" for v in row] for row in pivot.values],
            texttemplate="%{text}",
            textfont={"size": 13},
            hovertemplate=("Commodity: %{y}<br>Model: %{x}<br>Hit Rate: %{z:.1f}%<extra></extra>"),
        )
    )
    fig_heatmap.update_layout(
        xaxis_title="Model Variant",
        yaxis_title="",
        height=max(250, len(pivot.index) * 45),
        margin=dict(l=10, r=10, t=10, b=40),
    )
    st.plotly_chart(fig_heatmap, use_container_width=True)

st.divider()

# ── Section 4: Confidence Calibration ─────────────────────────────────────

st.subheader("Confidence Calibration")
st.caption(
    "Do higher confidence scores predict better outcomes? Each point represents "
    "a confidence decile. Perfect calibration follows the diagonal."
)

# Load detail data for calibration analysis
commodities = (
    sorted(df_per_commodity["commodity_symbol"].unique()) if not df_per_commodity.empty else []
)

cal_horizon = st.selectbox(
    "Calibration horizon",
    ["1d", "5d", "20d"],
    index=1,
    key="cal_horizon",
    format_func=lambda x: {"1d": "1-day", "5d": "5-day", "20d": "20-day"}[x],
)

# Attempt to load detail for all commodities for calibration
cal_frames = []
for sym in commodities:
    try:
        detail = fetch_backtest_detail(sym, limit=5000)
        if detail:
            cal_frames.append(pd.DataFrame(detail))
    except Exception:
        pass

if cal_frames:
    df_detail = pd.concat(cal_frames, ignore_index=True)
    df_detail["confidence_score"] = pd.to_numeric(df_detail["confidence_score"], errors="coerce")
    hit_field = f"hit_{cal_horizon}"

    # Filter to actionable signals with outcome data
    df_cal = df_detail[
        (df_detail["signal_direction"] != "WAIT") & (df_detail[hit_field].notna())
    ].copy()

    if not df_cal.empty:
        # Bin confidence into deciles
        df_cal["conf_bin"] = pd.cut(
            df_cal["confidence_score"],
            bins=[0.0, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.01],
            labels=["0.50", "0.55", "0.60", "0.65", "0.70", "0.75", "0.80", "0.85", "0.90", "0.95"],
            right=False,
        )

        fig_cal = go.Figure()

        # Diagonal reference line (perfect calibration)
        fig_cal.add_trace(
            go.Scatter(
                x=[50, 100],
                y=[50, 100],
                mode="lines",
                line=dict(dash="dash", color="#cbd5e1"),
                name="Perfect calibration",
                showlegend=True,
            )
        )

        for variant in VARIANT_ORDER:
            vdf = df_cal[df_cal["model_variant"] == variant]
            if vdf.empty:
                continue
            grouped = (
                vdf.groupby("conf_bin", observed=True)
                .agg(
                    hit_rate=(hit_field, "mean"),
                    count=(hit_field, "count"),
                )
                .reset_index()
            )
            grouped = grouped[grouped["count"] >= 3]
            if grouped.empty:
                continue

            fig_cal.add_trace(
                go.Scatter(
                    x=grouped["conf_bin"].astype(float) * 100,
                    y=grouped["hit_rate"] * 100,
                    mode="markers+lines",
                    marker=dict(
                        size=grouped["count"].clip(upper=20) + 5,
                        color=VARIANT_COLORS[variant],
                    ),
                    line=dict(color=VARIANT_COLORS[variant]),
                    name=variant,
                    hovertemplate=(
                        "Confidence: %{x:.0f}%<br>"
                        "Hit Rate: %{y:.1f}%<br>"
                        "Signals: %{marker.size}<extra></extra>"
                    ),
                )
            )

        fig_cal.update_layout(
            xaxis_title="Confidence Score (%)",
            yaxis_title="Actual Hit Rate (%)",
            xaxis_range=[45, 100],
            yaxis_range=[30, 100],
            height=400,
            margin=dict(l=10, r=10, t=10, b=40),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_cal, use_container_width=True)
    else:
        st.info("Not enough data for confidence calibration analysis.")
else:
    st.info("No detail data available for calibration analysis.")

st.divider()

# ── Section 5: Scenario Deep Dives ───────────────────────────────────────

st.subheader("Scenario Deep Dives")

commodity_select = st.selectbox(
    "Commodity",
    commodities if commodities else ["DC"],
    key="scenario_commodity",
)

variant_select = st.selectbox(
    "Model Variant",
    VARIANT_ORDER,
    index=2,
    key="scenario_variant",
)

try:
    scenario_data = fetch_backtest_detail(commodity_select, limit=2000)
except Exception as exc:
    st.warning(f"Failed to load detail data: {exc}")
    scenario_data = []

if scenario_data:
    df_scenario = pd.DataFrame(scenario_data)
    df_scenario["signal_date"] = pd.to_datetime(df_scenario["signal_date"])
    df_scenario["price_at_signal"] = pd.to_numeric(df_scenario["price_at_signal"], errors="coerce")

    # Filter to selected variant
    df_variant = df_scenario[df_scenario["model_variant"] == variant_select].copy()

    if not df_variant.empty:
        fig_timeline = go.Figure()

        # Price line
        fig_timeline.add_trace(
            go.Scatter(
                x=df_variant["signal_date"],
                y=df_variant["price_at_signal"],
                mode="lines",
                line=dict(color="#475569", width=1.5),
                name="Settlement Price",
            )
        )

        # Signal markers
        for direction, marker_symbol, color_hit, color_miss in [
            ("BUY", "triangle-up", "#10b981", "#d1d5db"),
            ("SELL", "triangle-down", "#ef4444", "#d1d5db"),
        ]:
            dir_df = df_variant[df_variant["signal_direction"] == direction]
            if dir_df.empty:
                continue
            hits = dir_df[dir_df["hit_5d"] == True]  # noqa: E712
            misses = dir_df[dir_df["hit_5d"] == False]  # noqa: E712

            if not hits.empty:
                fig_timeline.add_trace(
                    go.Scatter(
                        x=hits["signal_date"],
                        y=hits["price_at_signal"],
                        mode="markers",
                        marker=dict(
                            symbol=marker_symbol,
                            size=10,
                            color=color_hit,
                            line=dict(width=1, color="#1e293b"),
                        ),
                        name=f"{direction} (hit)",
                        hovertemplate=(
                            "Date: %{x|%Y-%m-%d}<br>"
                            f"Direction: {direction}<br>"
                            "Price: %{y:.4f}<extra></extra>"
                        ),
                    )
                )
            if not misses.empty:
                fig_timeline.add_trace(
                    go.Scatter(
                        x=misses["signal_date"],
                        y=misses["price_at_signal"],
                        mode="markers",
                        marker=dict(
                            symbol=marker_symbol,
                            size=8,
                            color=color_miss,
                            line=dict(width=1, color="#94a3b8"),
                        ),
                        name=f"{direction} (miss)",
                        hovertemplate=(
                            "Date: %{x|%Y-%m-%d}<br>"
                            f"Direction: {direction}<br>"
                            "Price: %{y:.4f}<extra></extra>"
                        ),
                    )
                )

        fig_timeline.update_layout(
            xaxis_title="Date",
            yaxis_title="Front-Month Price",
            height=400,
            margin=dict(l=10, r=10, t=10, b=40),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_timeline, use_container_width=True)

        # Summary stats for this variant
        actionable = df_variant[df_variant["signal_direction"] != "WAIT"]
        if not actionable.empty:
            sc1, sc2, sc3, sc4 = st.columns(4)
            total_actionable = len(actionable)
            hit_5d_count = actionable["hit_5d"].sum() if "hit_5d" in actionable.columns else 0
            sc1.metric("Actionable Signals", total_actionable)
            sc2.metric("BUY", len(actionable[actionable["signal_direction"] == "BUY"]))
            sc3.metric("SELL", len(actionable[actionable["signal_direction"] == "SELL"]))
            valid = actionable["hit_5d"].notna().sum()
            rate = hit_5d_count / valid * 100 if valid > 0 else 0
            sc4.metric("5d Hit Rate", f"{rate:.1f}%")
    else:
        st.info(f"No signals for {commodity_select} with {variant_select} model.")
else:
    st.info("No detail data available for scenario analysis.")

st.divider()

# ── Disclaimer ────────────────────────────────────────────────────────────

source_status = fetch_source_status()
cme_mode = "seed"
if source_status and "cme" in source_status:
    mode_val = source_status["cme"].get("mode", "seed")
    if "live" in str(mode_val):
        cme_mode = "live"

if cme_mode == "live":
    st.caption(
        "Backtest uses real CME settlement prices and government data sources. "
        "Results reflect actual market conditions but have not been validated "
        "across multiple complete market cycles."
    )
else:
    st.caption(
        "Backtest results use scenario-based seed data and demonstrate the "
        "analytical framework. Production accuracy requires live market data "
        "across multiple market cycles."
    )
