"""Trade signal decision cards page."""

from datetime import UTC, datetime

import streamlit as st

from dashboard.api_client import fetch_trade_signals

st.header("Trade Signals")
st.caption(
    "Rule-based BUY/WAIT/SELL recommendations combining curve shape analysis, "
    "seasonal positioning and margin trends."
)

# Filters
col_f1, col_f2 = st.columns(2)
with col_f1:
    commodity_filter = st.selectbox(
        "Commodity",
        [None, "DC", "CSC", "CB", "GDK", "GNF", "DY", "BLK"],
        format_func=lambda x: "All" if x is None else x,
    )
with col_f2:
    direction_filter = st.selectbox(
        "Direction",
        [None, "BUY", "WAIT", "SELL"],
        format_func=lambda x: "All" if x is None else x,
    )

try:
    signals = fetch_trade_signals(commodity=commodity_filter, direction=direction_filter)
except Exception as exc:
    st.error(f"Failed to load trade signals: {exc}")
    st.stop()

if not signals:
    st.info("No trade signals found.")
    st.stop()

# Classify active vs expired
now = datetime.now(UTC)
for s in signals:
    try:
        expires = datetime.fromisoformat(s["expires_at"])
        s["_active"] = expires > now
    except (ValueError, TypeError):
        s["_active"] = False

# Sort: active first, then by signal_date descending
signals.sort(key=lambda s: (not s["_active"], s.get("signal_date", "")), reverse=False)
signals.sort(key=lambda s: s["_active"], reverse=True)

# Summary metrics
total = len(signals)
active_count = sum(1 for s in signals if s["_active"])
buy_count = sum(1 for s in signals if s["direction"] == "BUY")
wait_count = sum(1 for s in signals if s["direction"] == "WAIT")
sell_count = sum(1 for s in signals if s["direction"] == "SELL")

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Total signals", total)
m2.metric("Active", active_count)
m3.metric("BUY", buy_count)
m4.metric("WAIT", wait_count)
m5.metric("SELL", sell_count)

st.divider()

# Signal cards
DIRECTION_COLORS = {"BUY": "#10b981", "WAIT": "#f59e0b", "SELL": "#ef4444"}

for signal in signals:
    direction = signal["direction"]
    color = DIRECTION_COLORS.get(direction, "#6b7280")
    confidence = float(signal.get("confidence", 0))
    confidence_pct = int(confidence * 100)
    is_active = signal["_active"]

    # Status and expiry text
    if is_active:
        try:
            expires = datetime.fromisoformat(signal["expires_at"])
            hours_left = max(0, (expires - now).total_seconds() / 3600)
            expiry_text = f"{hours_left:.1f} hours"
        except (ValueError, TypeError):
            expiry_text = "unknown"
        status_text = "Active"
    else:
        expiry_text = "Expired"
        status_text = "Expired"

    with st.container(border=True):
        header_col, date_col, badge_col = st.columns([2, 1, 1])
        with header_col:
            label = signal["commodity_symbol"]
            if not is_active:
                label += " (expired)"
            st.subheader(label)
        with date_col:
            st.caption(f"Signal date: {signal.get('signal_date', '-')}")
        with badge_col:
            st.markdown(
                f'<div style="background-color:{color};color:white;padding:4px 12px;'
                f'border-radius:4px;text-align:center;font-weight:bold;margin-top:8px">'
                f"{direction}</div>",
                unsafe_allow_html=True,
            )

        # Confidence bar
        st.progress(confidence, text=f"Confidence: {confidence_pct}%")

        # Rationale
        st.markdown(f"*{signal['rationale']}*")

        # Supporting metrics
        mc1, mc2, mc3, mc4 = st.columns(4)
        mc1.metric("Curve shape", signal.get("curve_shape", "-"))
        mc2.metric("Seasonal dev", f"{signal.get('seasonal_deviation_pct', 0)}%")
        mc3.metric("Margin trend", signal.get("crush_margin_trend", "-"))
        mc4.metric("Status", status_text)
