"""Reusable Plotly chart builders for the dashboard."""

from __future__ import annotations

import plotly.graph_objects as go

# Consistent color palette across all charts
COLORS = [
    "#1f77b4",  # blue
    "#ff7f0e",  # orange
    "#2ca02c",  # green
    "#d62728",  # red
    "#9467bd",  # purple
    "#8c564b",  # brown
    "#e377c2",  # pink
]

_LAYOUT_DEFAULTS = dict(
    template="plotly_white",
    font=dict(family="Inter, system-ui, sans-serif", size=12),
    margin=dict(l=60, r=30, t=50, b=50),
    hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)


def forward_curve_chart(
    points: list[dict],
    commodity: str,
    as_of_date: str,
    method: str,
) -> go.Figure:
    """Line chart for a single forward curve with knot points highlighted."""
    points = sorted(points, key=lambda p: p["curve_date"])
    dates = [p["curve_date"] for p in points]
    prices = [float(p["interpolated_price"]) for p in points]
    knots = [p for p in points if p["is_knot_point"]]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=prices,
            mode="lines",
            name="Interpolated curve",
            line=dict(color=COLORS[0], width=2),
        )
    )

    if knots:
        fig.add_trace(
            go.Scatter(
                x=[k["curve_date"] for k in knots],
                y=[float(k["interpolated_price"]) for k in knots],
                mode="markers",
                name="Settlement (knot) points",
                marker=dict(color=COLORS[1], size=8, symbol="diamond"),
            )
        )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=f"{commodity} Forward Curve - {as_of_date} ({method})",
        xaxis_title="Delivery date",
        yaxis_title="Price",
    )
    return fig


def compact_forward_curve_chart(
    points: list[dict],
    commodity: str,
    as_of_date: str,
) -> go.Figure:
    """Compact forward curve chart (400px height) for the landing page."""
    points = sorted(points, key=lambda p: p["curve_date"])
    dates = [p["curve_date"] for p in points]
    prices = [float(p["interpolated_price"]) for p in points]
    knots = [p for p in points if p["is_knot_point"]]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=prices,
            mode="lines",
            name="Forward curve",
            line=dict(color="#1B2A4A", width=2),
            showlegend=False,
        )
    )

    if knots:
        fig.add_trace(
            go.Scatter(
                x=[k["curve_date"] for k in knots],
                y=[float(k["interpolated_price"]) for k in knots],
                mode="markers",
                name="Settlements",
                marker=dict(color="#2E8B8B", size=7, symbol="diamond"),
                showlegend=False,
            )
        )

    fig.update_layout(**_LAYOUT_DEFAULTS)
    fig.update_layout(
        title=f"{commodity} Forward Curve ({as_of_date})",
        xaxis_title="Delivery date",
        yaxis_title="Price",
        height=400,
        margin=dict(l=50, r=20, t=40, b=40),
    )
    return fig


def compact_crush_margin_chart(data: list[dict]) -> go.Figure:
    """Compact crush margin time series (400px height) for the landing page."""
    dates = [d["settlement_date"] for d in data]
    margins = [float(d["crush_margin"]) for d in data]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=margins,
            mode="lines",
            name="Crush margin",
            line=dict(color="#1B2A4A", width=2),
            fill="tozeroy",
            fillcolor="rgba(46, 139, 139, 0.15)",
            showlegend=False,
        )
    )

    if margins:
        latest = margins[-1]
        fig.add_hline(
            y=latest,
            line_dash="dot",
            line_color="#2E8B8B",
            annotation_text=f"Current: ${latest:.2f}",
            annotation_position="top right",
        )

    fig.update_layout(**_LAYOUT_DEFAULTS)
    fig.update_layout(
        title="Dairy Crush Margin (90 days)",
        xaxis_title="Settlement date",
        yaxis_title="$/cwt",
        height=400,
        margin=dict(l=50, r=20, t=40, b=40),
    )
    return fig


def multi_curve_chart(
    curves: list[dict],
    commodity: str,
) -> go.Figure:
    """Overlay multiple curves on the same chart for historical comparison."""
    fig = go.Figure()

    for i, curve in enumerate(curves):
        dates = [p["curve_date"] for p in curve["points"]]
        prices = [float(p["interpolated_price"]) for p in curve["points"]]
        color = COLORS[i % len(COLORS)]

        fig.add_trace(
            go.Scatter(
                x=dates,
                y=prices,
                mode="lines",
                name=f"As of {curve['as_of_date']}",
                line=dict(color=color, width=2),
            )
        )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=f"{commodity} Forward Curve History",
        xaxis_title="Delivery date",
        yaxis_title="Price",
    )
    return fig


def crush_margin_chart(data: list[dict]) -> go.Figure:
    """Time series of crush margins with component prices on secondary axis."""
    data = sorted(data, key=lambda d: d["settlement_date"])
    dates = [d["settlement_date"] for d in data]
    margins = [float(d["crush_margin"]) for d in data]
    milk = [float(d["milk_price_cwt"]) for d in data]
    cheese = [float(d["cheese_price_lb"]) for d in data]

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=margins,
            mode="lines",
            name="Crush margin",
            line=dict(color=COLORS[0], width=2.5),
        )
    )

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=milk,
            mode="lines",
            name="Milk ($/cwt)",
            line=dict(color=COLORS[1], width=1, dash="dot"),
            yaxis="y2",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=cheese,
            mode="lines",
            name="Cheese ($/lb)",
            line=dict(color=COLORS[2], width=1, dash="dot"),
            yaxis="y2",
        )
    )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title="Dairy Crush Margin",
        xaxis_title="Settlement date",
        yaxis_title="Crush margin ($/cwt)",
        yaxis2=dict(
            title="Component price",
            overlaying="y",
            side="right",
            showgrid=False,
        ),
    )
    return fig


def feed_cost_index_chart(data: list[dict]) -> go.Figure:
    """Monthly feed cost per cow with shaded regime bands."""
    dates = [d["observation_date"] for d in data]
    costs = [float(d["monthly_feed_cost_per_cow"]) for d in data]
    avg_12 = [
        float(d["trailing_12mo_avg"]) if d["trailing_12mo_avg"] is not None else None for d in data
    ]

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=costs,
            mode="lines+markers",
            name="Monthly feed cost/cow",
            line=dict(color=COLORS[0], width=2.5),
            marker=dict(size=5),
        )
    )

    # Trailing 12-month average
    avg_dates = [d for d, a in zip(dates, avg_12, strict=True) if a is not None]
    avg_vals = [a for a in avg_12 if a is not None]
    if avg_vals:
        fig.add_trace(
            go.Scatter(
                x=avg_dates,
                y=avg_vals,
                mode="lines",
                name="12-month trailing avg",
                line=dict(color=COLORS[5], width=1.5, dash="dash"),
            )
        )

        # Elevated/depressed bands (10% above/below average)
        upper = [a * 1.1 for a in avg_vals]
        lower = [a * 0.9 for a in avg_vals]
        fig.add_trace(
            go.Scatter(
                x=avg_dates,
                y=upper,
                mode="lines",
                name="Elevated threshold (+10%)",
                line=dict(color=COLORS[3], width=1, dash="dot"),
            )
        )
        fig.add_trace(
            go.Scatter(
                x=avg_dates,
                y=lower,
                mode="lines",
                name="Depressed threshold (-10%)",
                line=dict(color=COLORS[2], width=1, dash="dot"),
            )
        )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title="Monthly Feed Cost per Dairy Cow",
        xaxis_title="Date",
        yaxis_title="Cost (USD)",
    )
    return fig


def feed_cost_breakdown_chart(data: list[dict]) -> go.Figure:
    """Stacked area chart of corn vs soybean meal contribution to total feed cost."""
    dates = [d["observation_date"] for d in data]
    corn_cost = [float(d["corn_per_bushel"]) * 29.5 for d in data]
    meal_cost = [float(d["meal_per_short_ton"]) * 0.12 for d in data]

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=corn_cost,
            mode="lines",
            name="Corn (~29.5 bu/mo)",
            line=dict(width=0),
            stackgroup="one",
            fillcolor="rgba(31, 119, 180, 0.5)",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=meal_cost,
            mode="lines",
            name="Soybean meal (~0.12 st/mo)",
            line=dict(width=0),
            stackgroup="one",
            fillcolor="rgba(255, 127, 14, 0.5)",
        )
    )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title="Feed Cost Breakdown: Corn vs Soybean Meal",
        xaxis_title="Date",
        yaxis_title="Monthly cost per cow (USD)",
    )
    return fig


def cold_storage_chart(data: list[dict]) -> go.Figure:
    """Cold storage inventory levels over time by commodity."""
    # Group by commodity
    commodities: dict[str, dict[str, list]] = {}
    for d in data:
        comm = d["commodity_desc"]
        if comm not in commodities:
            commodities[comm] = {"dates": [], "stocks": []}
        commodities[comm]["dates"].append(d["report_date"])
        commodities[comm]["stocks"].append(d["stocks_lbs"])

    fig = go.Figure()
    for i, (comm, values) in enumerate(sorted(commodities.items())):
        # Sort by date
        pairs = sorted(zip(values["dates"], values["stocks"], strict=True))
        dates = [p[0] for p in pairs]
        stocks = [p[1] / 1_000_000 for p in pairs]  # Convert to millions of lbs

        fig.add_trace(
            go.Scatter(
                x=dates,
                y=stocks,
                mode="lines+markers",
                name=comm,
                line=dict(color=COLORS[i % len(COLORS)], width=2),
                marker=dict(size=4),
            )
        )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title="Cold Storage Inventory Levels",
        xaxis_title="Report date",
        yaxis_title="Stocks (million lbs)",
    )
    return fig


def cold_storage_yoy_chart(data: list[dict]) -> go.Figure:
    """Year-over-year change bar chart for the most recent month."""
    # Get the latest report_date
    if not data:
        return go.Figure()

    latest_date = max(d["report_date"] for d in data)
    latest = [d for d in data if d["report_date"] == latest_date]

    commodities = [d["commodity_desc"] for d in latest]
    yoy_pcts = [
        float(d["yoy_change_pct"]) if d.get("yoy_change_pct") is not None else 0 for d in latest
    ]

    colors = [COLORS[2] if v < 0 else COLORS[3] for v in yoy_pcts]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=commodities,
            y=yoy_pcts,
            marker_color=colors,
            text=[f"{v:+.1f}%" for v in yoy_pcts],
            textposition="outside",
        )
    )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=f"Year-over-Year Inventory Change ({latest_date})",
        xaxis_title="Commodity",
        yaxis_title="YoY change (%)",
        showlegend=False,
    )
    return fig


def ndpsr_spot_chart(data: list[dict]) -> go.Figure:
    """NDPSR spot prices over time by commodity."""
    commodities: dict[str, dict[str, list]] = {}
    for d in data:
        comm = d["commodity_name"]
        if comm not in commodities:
            commodities[comm] = {"dates": [], "prices": [], "avgs": []}
        commodities[comm]["dates"].append(d["report_date"])
        commodities[comm]["prices"].append(float(d["spot_price"]))
        avg = d.get("rolling_4period_avg")
        commodities[comm]["avgs"].append(float(avg) if avg is not None else None)

    fig = go.Figure()
    for i, (comm, values) in enumerate(sorted(commodities.items())):
        pairs = sorted(
            zip(
                values["dates"],
                values["prices"],
                values["avgs"],
                strict=True,
            )
        )
        dates = [p[0] for p in pairs]
        prices = [p[1] for p in pairs]
        avgs = [p[2] for p in pairs]

        color = COLORS[i % len(COLORS)]
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=prices,
                mode="lines+markers",
                name=comm,
                line=dict(color=color, width=2),
                marker=dict(size=4),
            )
        )

        # Rolling average as dashed line
        avg_dates = [d for d, a in zip(dates, avgs, strict=True) if a is not None]
        avg_vals = [a for a in avgs if a is not None]
        if avg_vals:
            fig.add_trace(
                go.Scatter(
                    x=avg_dates,
                    y=avg_vals,
                    mode="lines",
                    name=f"{comm} (4-period avg)",
                    line=dict(color=color, width=1, dash="dash"),
                    showlegend=False,
                )
            )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title="NDPSR Dairy Spot Prices",
        xaxis_title="Report date",
        yaxis_title="Price ($/lb)",
    )
    return fig


def ndpsr_basis_chart(data: list[dict]) -> go.Figure:
    """Spot-vs-futures basis over time by commodity."""
    commodities: dict[str, dict[str, list]] = {}
    for d in data:
        comm = d["commodity_symbol"]
        if comm not in commodities:
            commodities[comm] = {"dates": [], "basis": []}
        commodities[comm]["dates"].append(d["report_date"])
        commodities[comm]["basis"].append(float(d["basis"]))

    fig = go.Figure()
    for i, (comm, values) in enumerate(sorted(commodities.items())):
        pairs = sorted(zip(values["dates"], values["basis"], strict=True))
        dates = [p[0] for p in pairs]
        basis = [p[1] for p in pairs]

        fig.add_trace(
            go.Scatter(
                x=dates,
                y=basis,
                mode="lines+markers",
                name=comm,
                line=dict(color=COLORS[i % len(COLORS)], width=2),
                marker=dict(size=4),
            )
        )

    # Zero line for reference
    fig.add_hline(
        y=0,
        line_dash="dash",
        line_color="gray",
        annotation_text="Zero basis",
    )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title="Spot vs Futures Basis (NDPSR Spot - CME Futures)",
        xaxis_title="Report date",
        yaxis_title="Basis ($/lb)",
    )
    return fig


def ndpsr_basis_distribution(data: list[dict]) -> go.Figure:
    """Histogram of basis values showing typical range."""
    if not data:
        return go.Figure()

    basis_values = [float(d["basis"]) for d in data]

    fig = go.Figure()
    fig.add_trace(
        go.Histogram(
            x=basis_values,
            nbinsx=30,
            marker_color=COLORS[0],
            opacity=0.8,
            name="Basis distribution",
        )
    )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title="Basis Distribution (All Commodities)",
        xaxis_title="Basis ($/lb)",
        yaxis_title="Frequency",
        showlegend=False,
    )
    return fig


def seasonality_chart(data: list[dict], commodity: str) -> go.Figure:
    """Current vs historical average prices by contract month."""
    import calendar

    # Convert contract_month date strings to short month labels (e.g. "Mar 26")
    labels: list[str] = []
    for d in data:
        cm = d["contract_month"]
        if isinstance(cm, str):
            parts = cm.split("-")
            mon = int(parts[1])
            yr = parts[0][2:]  # last 2 digits of year
            labels.append(f"{calendar.month_abbr[mon]} {yr}")
        else:
            labels.append(str(cm))

    current = [float(d["current_price"]) for d in data]
    historical = [float(d["historical_avg_price"]) for d in data]

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=labels,
            y=historical,
            mode="lines+markers",
            name="Historical average",
            line=dict(color=COLORS[5], width=2, dash="dash"),
            marker=dict(size=6),
        )
    )

    fig.add_trace(
        go.Scatter(
            x=labels,
            y=current,
            mode="lines+markers",
            name="Current price",
            line=dict(color=COLORS[0], width=2),
            marker=dict(size=6),
        )
    )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=f"{commodity} Seasonal Comparison",
        xaxis_title="Contract month",
        xaxis_type="category",
        yaxis_title="Price",
    )
    return fig


def anomaly_scatter(data: list[dict]) -> go.Figure:
    """Scatter plot of z-scores with anomaly threshold lines."""
    dates = [d["settlement_date"] for d in data]
    z_scores = [float(d["z_score"]) if d["z_score"] is not None else 0 for d in data]
    is_anomaly = [d["is_anomaly"] for d in data]
    symbols = [d["commodity_symbol"] for d in data]

    colors = [COLORS[3] if a else COLORS[0] for a in is_anomaly]
    sizes = [10 if a else 5 for a in is_anomaly]

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=z_scores,
            mode="markers",
            marker=dict(color=colors, size=sizes),
            text=[f"{s}: z={z:.2f}" for s, z in zip(symbols, z_scores, strict=True)],
            hovertemplate="%{text}<extra></extra>",
            showlegend=False,
        )
    )

    # Threshold lines at +/- 2 std
    fig.add_hline(y=2.0, line_dash="dash", line_color=COLORS[3], annotation_text="+2 std")
    fig.add_hline(y=-2.0, line_dash="dash", line_color=COLORS[3], annotation_text="-2 std")

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title="Settlement Price Anomalies (Rolling 30-day Z-Score)",
        xaxis_title="Settlement date",
        yaxis_title="Z-score",
    )
    return fig


def cot_net_positioning_chart(
    data: list[dict], commodity: str, settlements: list[dict] | None = None
) -> go.Figure:
    """Dual-axis chart: managed money net position bars + optional price line."""
    from plotly.subplots import make_subplots

    dates = [d["report_date"] for d in data]
    mm_net = [d["managed_money_net"] for d in data]

    bar_colors = [COLORS[2] if v >= 0 else COLORS[3] for v in mm_net]

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    fig.add_trace(
        go.Bar(
            x=dates,
            y=mm_net,
            name="Managed Money Net",
            marker_color=bar_colors,
            opacity=0.7,
        ),
        secondary_y=False,
    )

    # Overlay price if settlement data provided
    if settlements:
        price_dates = [
            s["report_date"] if "report_date" in s else s.get("settlement_date")
            for s in settlements
        ]
        prices = [float(s.get("settlement_price", s.get("price_per_unit", 0))) for s in settlements]
        fig.add_trace(
            go.Scatter(
                x=price_dates,
                y=prices,
                name="Price",
                line=dict(color=COLORS[0], width=2),
            ),
            secondary_y=True,
        )

    # Shade extreme zones
    if mm_net:
        sorted_vals = sorted(mm_net)
        p90 = sorted_vals[int(len(sorted_vals) * 0.9)] if len(sorted_vals) > 10 else max(mm_net)
        p10 = sorted_vals[int(len(sorted_vals) * 0.1)] if len(sorted_vals) > 10 else min(mm_net)
        fig.add_hline(
            y=p90,
            line_dash="dot",
            line_color=COLORS[3],
            annotation_text="90th pctl",
            secondary_y=False,
        )
        fig.add_hline(
            y=p10,
            line_dash="dot",
            line_color=COLORS[2],
            annotation_text="10th pctl",
            secondary_y=False,
        )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=f"{commodity} - Managed Money Net Positioning",
        barmode="relative",
    )
    fig.update_yaxes(title_text="Net Contracts", secondary_y=False)
    fig.update_yaxes(title_text="Price", secondary_y=True)
    return fig


def cot_composition_chart(data: list[dict], commodity: str) -> go.Figure:
    """Stacked area chart showing open interest distribution by trader category."""
    dates = [d["report_date"] for d in data]

    fig = go.Figure()

    categories = [
        ("producer_merchant_long", "Producer/Merchant", COLORS[0]),
        ("managed_money_long", "Managed Money", COLORS[1]),
        ("swap_dealer_long", "Swap Dealers", COLORS[4]),
        ("other_reportable_long", "Other Reportable", COLORS[5]),
    ]

    for key, name, color in categories:
        values = [d.get(key, 0) or 0 for d in data]
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=values,
                name=name,
                stackgroup="long",
                fillcolor=color,
                line=dict(width=0.5, color=color),
            )
        )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=f"{commodity} - Open Interest Composition (Long Side)",
        yaxis_title="Contracts",
    )
    return fig
