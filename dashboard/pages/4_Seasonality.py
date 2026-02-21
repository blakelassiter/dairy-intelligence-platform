"""Seasonality analysis page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_commodities, fetch_seasonality
from dashboard.components.charts import seasonality_chart

st.header("Seasonality")
st.caption("Current prices vs historical seasonal averages with deviation metrics")

try:
    commodities = fetch_commodities()
except Exception as exc:
    st.error(f"Failed to connect to API: {exc}")
    st.stop()

symbols = [c["symbol"] for c in commodities]
names = {c["symbol"]: c["name"] for c in commodities}

dc_index = symbols.index("DC") if "DC" in symbols else 0
selected = st.selectbox(
    "Commodity",
    symbols,
    index=dc_index,
    format_func=lambda s: f"{s} - {names[s]}",
    key="season_commodity",
)

if selected:
    try:
        data = fetch_seasonality(selected)
    except Exception as exc:
        st.warning(f"No seasonality data for {selected}: {exc}")
        st.stop()

    if not data:
        st.info("No seasonality data available for this commodity.")
        st.stop()

    # Group rows by settlement_date and pick the latest date with enough
    # contract months for a meaningful seasonal chart (partial-day ingestion
    # may leave the absolute latest date with only 1-2 rows).
    from collections import Counter

    date_counts = Counter(d["settlement_date"] for d in data)
    # Prefer the most recent date that has at least 6 contract months
    candidates = sorted(date_counts.keys(), reverse=True)
    latest_date = candidates[0]
    for dt in candidates:
        if date_counts[dt] >= 6:
            latest_date = dt
            break
    latest = [d for d in data if d["settlement_date"] == latest_date]
    latest.sort(key=lambda d: d["contract_month"])

    st.plotly_chart(
        seasonality_chart(latest, selected),
        use_container_width=True,
    )

    # Deviation table
    st.subheader("Seasonal deviations")
    df = pd.DataFrame(latest)
    for c in ["current_price", "historical_avg_price", "deviation_pct", "z_score"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    display_cols = [
        "contract_month",
        "current_price",
        "historical_avg_price",
        "deviation_pct",
        "z_score",
    ]
    available = [c for c in display_cols if c in df.columns]
    st.dataframe(
        df[available].style.format(
            {
                "current_price": "{:.4f}",
                "historical_avg_price": "{:.4f}",
                "deviation_pct": "{:.2f}%",
                "z_score": "{:.2f}",
            }
        ),
        use_container_width=True,
    )

    # Highlight outliers
    outliers = df[df["z_score"].abs() > 2.0] if "z_score" in df.columns else pd.DataFrame()
    if not outliers.empty:
        st.warning(
            f"{len(outliers)} contract month(s) with z-score beyond +/- 2 standard deviations"
        )
