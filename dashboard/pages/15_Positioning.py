"""CFTC Commitments of Traders institutional positioning page."""

import pandas as pd
import streamlit as st

from dashboard.api_client import fetch_cot_history, fetch_cot_summary
from dashboard.components.charts import cot_composition_chart, cot_net_positioning_chart

# Commodity display names
_SYMBOL_NAMES = {
    "DC": "Class III Milk",
    "CSC": "Cash-Settled Cheese",
    "CB": "Cash-Settled Butter",
    "GDK": "Class IV Milk",
    "GNF": "Nonfat Dry Milk",
}

st.header("Institutional Positioning")
st.caption(
    "CFTC Commitments of Traders data shows how commercial hedgers, "
    "managed money and other traders are positioned in dairy futures. "
    "When managed money is heavily long at extreme levels, it historically "
    "precedes price declines. When commercials are aggressively short at "
    "extremes, it signals producer hedging against expected weakness."
)

# ---- Section 1: Positioning Summary Cards ----
try:
    summary_data = fetch_cot_summary()
except Exception as exc:
    st.error(f"Failed to load COT summary: {exc}")
    st.stop()

if not summary_data:
    st.info("No COT positioning data available.")
    st.stop()

st.subheader("Positioning Summary")
cols = st.columns(min(len(summary_data), 3))
for i, item in enumerate(summary_data):
    col = cols[i % len(cols)]
    symbol = item["cme_symbol"]
    name = _SYMBOL_NAMES.get(symbol, symbol)
    mm_net = item["managed_money_net"]
    mm_pctile = float(item["managed_money_net_pctile"])
    mm_change = item.get("managed_money_net_change")

    # Direction arrow
    direction = "Long" if mm_net > 0 else "Short" if mm_net < 0 else "Flat"

    # Percentile color
    if mm_pctile > 90 or mm_pctile < 10:
        pctile_color = "red"
    elif mm_pctile > 75 or mm_pctile < 25:
        pctile_color = "orange"
    else:
        pctile_color = "green"

    with col:
        st.markdown(f"**{name}** ({symbol})")
        st.metric(
            label="Managed Money Net",
            value=f"{mm_net:+,d} ({direction})",
            delta=f"{mm_change:+,d} WoW" if mm_change is not None else None,
        )
        st.markdown(
            f'<span style="color:{pctile_color};font-weight:bold;">'
            f"Percentile: {mm_pctile:.0f}th</span>",
            unsafe_allow_html=True,
        )
        if item.get("contrarian_signal"):
            bias = item.get("directional_bias", "")
            st.warning(f"Contrarian signal: {bias}")

# ---- Section 2: Net Positioning Chart ----
st.divider()
st.subheader("Net Positioning History")

_ORDERED_SYMBOLS = ["DC", "CSC", "CB", "GDK", "GNF"]
symbol_options = [f"{s} - {_SYMBOL_NAMES.get(s, s)}" for s in _ORDERED_SYMBOLS]
selected_label = st.selectbox("Commodity", symbol_options, index=0)
selected_symbol = selected_label.split(" - ")[0] if selected_label else "DC"

try:
    history_data = fetch_cot_history(selected_symbol, limit=156)
except Exception as exc:
    st.error(f"Failed to load positioning history: {exc}")
    history_data = []

if history_data:
    # Reverse for chronological order (API returns desc)
    history_data = list(reversed(history_data))

    st.plotly_chart(
        cot_net_positioning_chart(history_data, selected_symbol),
        use_container_width=True,
    )

    # ---- Section 3: Open Interest Composition ----
    st.subheader("Commercial vs. Speculative Positioning")
    st.plotly_chart(
        cot_composition_chart(history_data, selected_symbol),
        use_container_width=True,
    )
else:
    st.info(f"No positioning history available for {selected_symbol}.")

# ---- Section 4: Positioning Extremes Table ----
st.divider()
st.subheader("Positioning Extremes")
st.caption(
    "All commodities sorted by positioning extremity. "
    "Rows where managed money and commercials are at opposite extremes "
    "represent the strongest contrarian signals."
)

if summary_data:
    table_rows = []
    for item in summary_data:
        mm_pctile = float(item["managed_money_net_pctile"])
        pm_pctile = float(item["producer_merchant_net_pctile"])
        # Measure extremity as distance from 50th percentile
        extremity = max(abs(mm_pctile - 50), abs(pm_pctile - 50))
        table_rows.append(
            {
                "Symbol": item["cme_symbol"],
                "Commodity": item.get("commodity", ""),
                "MM Net": item["managed_money_net"],
                "MM Pctile": f"{mm_pctile:.0f}th",
                "MM Extreme": (
                    "Long"
                    if item["managed_money_extreme_long"]
                    else "Short"
                    if item["managed_money_extreme_short"]
                    else ""
                ),
                "PM Net": item["producer_merchant_net"],
                "PM Pctile": f"{pm_pctile:.0f}th",
                "PM Extreme": (
                    "Long"
                    if item["producer_merchant_extreme_long"]
                    else "Short"
                    if item["producer_merchant_extreme_short"]
                    else ""
                ),
                "Contrarian": "Yes" if item.get("contrarian_signal") else "",
                "Bias": item.get("directional_bias", "neutral"),
                "_extremity": extremity,
            }
        )

    df_table = pd.DataFrame(table_rows)
    df_table = df_table.sort_values("_extremity", ascending=False)
    display_cols = [c for c in df_table.columns if not c.startswith("_")]
    st.dataframe(df_table[display_cols], use_container_width=True, hide_index=True)

# ---- Expandable data ----
if history_data:
    with st.expander("Raw positioning data"):
        df = pd.DataFrame(history_data)
        display_cols = [
            "report_date",
            "cme_symbol",
            "open_interest",
            "managed_money_net",
            "managed_money_net_pctile",
            "producer_merchant_net",
            "producer_merchant_net_pctile",
        ]
        available = [c for c in display_cols if c in df.columns]
        st.dataframe(df[available], use_container_width=True)
