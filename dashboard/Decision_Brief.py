"""Dairy Intelligence Platform - Decision Brief."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from dashboard.api_client import (
    fetch_source_status,
    landing_fetch_cold_storage,
    landing_fetch_crush_margins,
    landing_fetch_curve,
    landing_fetch_dislocations,
    landing_fetch_feed_cost_index,
    landing_fetch_market_drivers,
    landing_fetch_settlements,
    landing_fetch_signals,
    landing_fetch_var,
)
from dashboard.components.charts import (
    compact_crush_margin_chart,
    compact_forward_curve_chart,
)

st.set_page_config(
    page_title="Dairy Intelligence Platform",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Design tokens ──────────────────────────────────────────────────────

_NAVY = "#1B2A4A"
_TEAL = "#2E8B8B"
_CORAL = "#E85D4A"
_GRAY = "#6B7280"
_LIGHT_GRAY = "#F3F4F6"
_WHITE = "#FFFFFF"

_INSTRUMENTS = ["DC", "CSC", "CB", "DY", "GDK", "GNF", "BLK"]

_INSTRUMENT_NAMES: dict[str, str] = {
    "DC": "Class III Milk",
    "CSC": "Cash-Settled Cheese",
    "CB": "Cash-Settled Butter",
    "DY": "Dry Whey",
    "GDK": "Class IV Milk",
    "GNF": "Nonfat Dry Milk",
    "BLK": "Block Cheese",
}

_INSTRUMENT_UNITS: dict[str, str] = {
    "DC": "$/cwt",
    "CSC": "$/lb",
    "CB": "$/lb",
    "DY": "$/lb",
    "GDK": "$/cwt",
    "GNF": "$/lb",
    "BLK": "$/lb",
}

_MODE_LABELS = {"live": "Live", "seed": "Seed"}
_SOURCE_NAMES = {"cme": "CME", "usda": "USDA", "fred": "FRED", "eia": "EIA"}

_DIRECTION_COLORS = {"BUY": _TEAL, "WAIT": _GRAY, "SELL": _CORAL}
_BIAS_COLORS = {"bullish": _TEAL, "bearish": _CORAL, "neutral": _GRAY}


# ── Global styles ──────────────────────────────────────────────────────

st.markdown(
    """<style>
    .block-container {padding-top: 1.5rem; padding-bottom: 1rem;}
    .narrative {
        font-family: Georgia, 'Times New Roman', serif;
        font-size: 15px;
        line-height: 1.7;
        max-width: 900px;
    }
    .narrative p {margin-bottom: 1rem;}
    .rec-list {
        font-family: Georgia, 'Times New Roman', serif;
        font-size: 15px;
        line-height: 1.7;
        padding-left: 1.2rem;
    }
    .rec-list li {margin-bottom: 0.6rem;}
    .unavailable {
        opacity: 0.6;
        font-style: italic;
        font-size: 13px;
        padding: 8px 0;
    }
    </style>""",
    unsafe_allow_html=True,
)


# ── Helpers ────────────────────────────────────────────────────────────


def _front_month_prices(
    settlements: list[dict],
) -> tuple[float | None, float | None]:
    """Return (current_price, previous_price) for front-month contracts."""
    if not settlements:
        return None, None

    by_date: dict[str, float] = {}
    for s in settlements:
        sd = s["settlement_date"]
        if sd not in by_date:
            by_date[sd] = float(s["price"])

    sorted_dates = sorted(by_date, reverse=True)
    current = by_date[sorted_dates[0]] if sorted_dates else None
    previous = by_date[sorted_dates[1]] if len(sorted_dates) >= 2 else None
    return current, previous


def _unavailable(label: str) -> str:
    """Return HTML for an unavailable-data notice."""
    return f'<span class="unavailable">{label}</span>'


def _trend_for_settlements(settlements: list[dict]) -> str:
    """Return a 30-day trend arrow based on settlement history."""
    if not settlements:
        return ""
    by_date: dict[str, float] = {}
    for s in settlements:
        sd = s["settlement_date"]
        if sd not in by_date:
            by_date[sd] = float(s["price"])
    sorted_dates = sorted(by_date)
    if len(sorted_dates) < 5:
        return ""
    oldest = by_date[sorted_dates[0]]
    newest = by_date[sorted_dates[-1]]
    if oldest == 0:
        return ""
    pct = ((newest - oldest) / oldest) * 100
    if pct > 1.0:
        return f'<span style="color:{_TEAL};font-size:11px">&#9650; 30d</span>'
    if pct < -1.0:
        return f'<span style="color:{_CORAL};font-size:11px">&#9660; 30d</span>'
    return f'<span style="color:{_GRAY};font-size:11px">&#8594; 30d</span>'


def _cold_storage_trend(cold_data: list[dict], commodity_prefix: str) -> str:
    """Determine cold storage trend (building/drawing/stable) for a commodity."""
    relevant = [
        d
        for d in cold_data
        if d.get("commodity_desc", "").upper().startswith(commodity_prefix.upper())
    ]
    if not relevant:
        return "unknown"
    relevant.sort(key=lambda d: d.get("report_date", ""), reverse=True)
    latest = relevant[0]
    return latest.get("trend", "unknown")


def _cold_storage_consecutive_months(
    cold_data: list[dict],
    commodity_prefix: str,
    direction: str,
) -> int:
    """Count consecutive months of a given trend direction."""
    relevant = [
        d
        for d in cold_data
        if d.get("commodity_desc", "").upper().startswith(commodity_prefix.upper())
    ]
    if not relevant:
        return 0
    relevant.sort(key=lambda d: d.get("report_date", ""), reverse=True)
    count = 0
    for d in relevant:
        if d.get("trend") == direction:
            count += 1
        else:
            break
    return count


# ═══════════════════════════════════════════════════════════════════════
# Data fetching
# ═══════════════════════════════════════════════════════════════════════

ninety_days_ago = (date.today() - timedelta(days=90)).isoformat()
three_sixty_five_ago = (date.today() - timedelta(days=365)).isoformat()

# Fetch all data sources with graceful degradation
settlements_by_sym: dict[str, list[dict]] = {}
for _sym in _INSTRUMENTS:
    settlements_by_sym[_sym] = landing_fetch_settlements(_sym)

signals = landing_fetch_signals()
dislocations = landing_fetch_dislocations()
var_data = landing_fetch_var()
crush_data_90d = landing_fetch_crush_margins(start_date=ninety_days_ago)
crush_data_12m = landing_fetch_crush_margins(start_date=three_sixty_five_ago)
curve_data = landing_fetch_curve("DC")
drivers = landing_fetch_market_drivers()
feed_index = landing_fetch_feed_cost_index()
cold_storage = landing_fetch_cold_storage()


# ═══════════════════════════════════════════════════════════════════════
# Sidebar (minimal)
# ═══════════════════════════════════════════════════════════════════════

with st.sidebar:
    st.subheader("Dairy Intelligence")

    st.markdown("**Data Sources**")
    source_status = fetch_source_status()
    if source_status is None:
        st.caption("API unreachable")
    else:
        last_run: str | None = None
        for key, display_name in _SOURCE_NAMES.items():
            info = source_status.get(key, {})
            mode = info.get("mode", "unknown")
            lbl = _MODE_LABELS.get(mode, "Unknown")
            color = "green" if mode == "live" else "gray"
            st.markdown(f":{color}[{lbl}] {display_name}")
            ts = info.get("last_ingestion")
            if ts and (last_run is None or ts > last_run):
                last_run = ts
        if last_run:
            st.caption(f"Last pipeline run: {last_run}")

    st.divider()
    st.caption("v0.1.0")


# ═══════════════════════════════════════════════════════════════════════
# Page header
# ═══════════════════════════════════════════════════════════════════════

st.title("Dairy Market Decision Brief")
st.caption(date.today().strftime("%B %d, %Y"))


# ═══════════════════════════════════════════════════════════════════════
# Section 1 - Market Snapshot
# ═══════════════════════════════════════════════════════════════════════

st.header("Market Snapshot")

cols = st.columns(len(_INSTRUMENTS))
for col, symbol in zip(cols, _INSTRUMENTS, strict=True):
    settlements = settlements_by_sym[symbol]
    current, previous = _front_month_prices(settlements)
    unit = _INSTRUMENT_UNITS.get(symbol, "")
    name = _INSTRUMENT_NAMES.get(symbol, symbol)
    trend_arrow = _trend_for_settlements(settlements)

    with col:
        if current is None:
            st.markdown(
                f'<div style="text-align:center;padding:10px 4px;'
                f'border:1px solid rgba(128,128,128,0.2);border-radius:6px">'
                f'<div style="font-weight:bold;font-size:14px">'
                f"{symbol}</div>"
                f'<div style="font-size:11px;color:{_GRAY}">{name}</div>'
                f'<div style="color:{_GRAY};font-size:12px;margin-top:4px">'
                f"Unavailable</div></div>",
                unsafe_allow_html=True,
            )
        else:
            # Determine change
            change_html = ""
            if previous is not None and previous != 0:
                change = current - previous
                pct = (change / previous) * 100
                if change > 0:
                    change_color = _TEAL
                    arrow = "&#9650;"
                elif change < 0:
                    change_color = _CORAL
                    arrow = "&#9660;"
                else:
                    change_color = _GRAY
                    arrow = ""
                change_html = (
                    f'<div style="font-size:11px;color:{change_color}">'
                    f"{arrow} {change:+.4f} ({pct:+.1f}%)</div>"
                )

            st.markdown(
                f'<div style="text-align:center;padding:10px 4px;'
                f'border:1px solid rgba(128,128,128,0.2);border-radius:6px">'
                f'<div style="font-weight:bold;font-size:14px">'
                f"{symbol}</div>"
                f'<div style="font-size:11px;color:{_GRAY}">{name}</div>'
                f'<div style="font-size:20px;font-weight:bold;'
                f'margin:4px 0">${current:.4f}</div>'
                f'<div style="font-size:10px;color:{_GRAY}">{unit}</div>'
                f"{change_html}"
                f'<div style="margin-top:2px">{trend_arrow}</div>'
                f"</div>",
                unsafe_allow_html=True,
            )


# ═══════════════════════════════════════════════════════════════════════
# Section 2 - Market Intelligence Summary (the Decision Brief)
# ═══════════════════════════════════════════════════════════════════════

st.header("Market Intelligence Summary")

narrative_parts: list[str] = []

# ── Market Conditions ──────────────────────────────────────────────────

conditions_text = ""
try:
    dc_current, _ = _front_month_prices(settlements_by_sym.get("DC", []))

    # Curve shape: compare front vs deferred
    curve_shape_text = ""
    if curve_data and curve_data.get("points"):
        points = curve_data["points"]
        knots = [p for p in points if p["is_knot_point"]]
        if len(knots) >= 2:
            knots_sorted = sorted(knots, key=lambda p: p["curve_date"])
            front_price = float(knots_sorted[0]["interpolated_price"])
            back_price = float(knots_sorted[-1]["interpolated_price"])
            spread = back_price - front_price
            shape = "contango" if spread > 0 else "backwardation"
            curve_shape_text = (
                f" with the forward curve in {shape} (${abs(spread):.2f} spread to deferred)"
            )

    # Crush margin vs average
    margin_text = ""
    if crush_data_90d:
        sorted_crush = sorted(crush_data_90d, key=lambda d: d["settlement_date"], reverse=True)
        current_margin = float(sorted_crush[0]["crush_margin"])

        if crush_data_12m and len(crush_data_12m) > 1:
            avg_margin = sum(float(d["crush_margin"]) for d in crush_data_12m) / len(crush_data_12m)
            if avg_margin != 0:
                margin_vs_avg = ((current_margin - avg_margin) / abs(avg_margin)) * 100
                direction_word = "above" if margin_vs_avg > 0 else "below"
                margin_text = (
                    f" Crush margins are ${current_margin:.2f}/cwt, "
                    f"{abs(margin_vs_avg):.0f}% {direction_word} "
                    f"the trailing 12-month average of ${avg_margin:.2f}."
                )

                # Curve structure implication
                if curve_shape_text and "contango" in curve_shape_text:
                    margin_text += (
                        " The curve structure suggests the market expects"
                        " gradual price increases through the deferred months."
                    )
                elif curve_shape_text and "backwardation" in curve_shape_text:
                    margin_text += (
                        " The backwardated curve structure signals near-term"
                        " supply tightness relative to deferred expectations."
                    )
            else:
                margin_text = f" Crush margins are ${current_margin:.2f}/cwt."
        else:
            margin_text = f" Crush margins are ${current_margin:.2f}/cwt."

    if dc_current is not None:
        conditions_text = (
            f"Class III milk is trading at ${dc_current:.2f}/cwt{curve_shape_text}.{margin_text}"
        )
except Exception:
    conditions_text = ""

if conditions_text:
    narrative_parts.append(f"<strong>Market Conditions.</strong> {conditions_text}")
else:
    narrative_parts.append(
        f"<strong>Market Conditions.</strong> {_unavailable('Settlement data unavailable.')}"
    )

# ── Leading Indicators ─────────────────────────────────────────────────

indicators_text = ""
try:
    indicator_sentences: list[str] = []

    # Feed cost regime
    if feed_index:
        sorted_feed = sorted(feed_index, key=lambda d: d["observation_date"], reverse=True)
        latest_feed = sorted_feed[0]
        regime = latest_feed.get("cost_regime", "normal")
        mom_change = latest_feed.get("mom_change_pct")
        if regime in ("elevated", "depressed"):
            feed_sentence = f"Feed costs are in the {regime} regime"
            if mom_change is not None:
                feed_sentence += f" with month-over-month change of {float(mom_change):+.1f}%"
            feed_sentence += "."
            indicator_sentences.append(feed_sentence)

    # Top market drivers by absolute correlation
    if drivers:
        top_drivers = sorted(
            drivers,
            key=lambda d: abs(float(d.get("correlation", 0))),
            reverse=True,
        )[:2]
        for drv in top_drivers:
            corr = float(drv.get("correlation", 0))
            lead = drv.get("lead_months", 0)
            name = drv.get("driver", "Unknown")
            instrument = drv.get("affected_instrument", "")
            bias = drv.get("directional_bias", "neutral")
            trend_pct = drv.get("indicator_trend_pct")

            drv_sentence = (
                f"{name} shows r={corr:.2f} correlation with {instrument} at {lead}-month lag"
            )
            if bias != "neutral":
                drv_sentence += f", signaling {bias} pressure"
            if trend_pct is not None:
                drv_sentence += f" (indicator trend: {float(trend_pct):+.1f}%)"
            drv_sentence += "."
            indicator_sentences.append(drv_sentence)

    # Cold storage trend
    if cold_storage:
        cheese_months = _cold_storage_consecutive_months(cold_storage, "CHEESE", "drawing")
        if cheese_months >= 2:
            indicator_sentences.append(
                f"Cheese cold storage has been drawing for {cheese_months}"
                f" consecutive months, supporting current cheese price levels."
            )
        else:
            cheese_months_building = _cold_storage_consecutive_months(
                cold_storage,
                "CHEESE",
                "building",
            )
            if cheese_months_building >= 2:
                indicator_sentences.append(
                    f"Cheese cold storage has been building for"
                    f" {cheese_months_building} consecutive months,"
                    f" suggesting potential downward pressure on cheese prices."
                )

        butter_trend = _cold_storage_trend(cold_storage, "BUTTER")
        if butter_trend in ("building", "drawing"):
            indicator_sentences.append(f"Butter inventories are {butter_trend}.")

    if indicator_sentences:
        indicators_text = " ".join(indicator_sentences)
except Exception:
    indicators_text = ""

if indicators_text:
    narrative_parts.append(f"<strong>Leading Indicators.</strong> {indicators_text}")
else:
    narrative_parts.append(
        f"<strong>Leading Indicators.</strong> "
        f"{_unavailable('Leading indicator data unavailable.')}"
    )

# ── Active Opportunities ───────────────────────────────────────────────

opportunities_text = ""
try:
    opp_sentences: list[str] = []

    if signals:
        buy_n = sum(1 for s in signals if s.get("direction") == "BUY")
        sell_n = sum(1 for s in signals if s.get("direction") == "SELL")
        wait_n = sum(1 for s in signals if s.get("direction") == "WAIT")
        opp_sentences.append(
            f"The platform identifies {buy_n} active BUY signals,"
            f" {wait_n} WAIT and {sell_n} SELL across instruments."
        )

        # Highest confidence signal
        top_sig = max(signals, key=lambda s: float(s.get("confidence", 0)))
        sig_conf = float(top_sig.get("confidence", 0))
        sig_dir = top_sig.get("direction", "")
        sig_sym = top_sig.get("commodity_symbol", "")
        sig_name = _INSTRUMENT_NAMES.get(sig_sym, sig_sym)
        rationale = top_sig.get("rationale", "")
        if len(rationale) > 120:
            rationale = rationale[:117] + "..."
        opp_sentences.append(
            f"Highest-confidence signal: {sig_dir} {sig_name} ({sig_sym})"
            f" at {sig_conf:.2f} confidence." + (f" {rationale}" if rationale else "")
        )

    if dislocations:
        top_dloc = max(dislocations, key=lambda d: abs(float(d.get("z_score", 0))))
        z = float(top_dloc.get("z_score", 0))
        val = float(top_dloc.get("estimated_value_per_unit", 0))
        spread_name = top_dloc.get("spread_name", "Unknown")
        opp_sentences.append(
            f"The {spread_name} spread has widened to {z:.2f} sigma,"
            f" representing a ${val:,.0f} per-unit opportunity."
        )

    if opp_sentences:
        opportunities_text = " ".join(opp_sentences)
except Exception:
    opportunities_text = ""

if opportunities_text:
    narrative_parts.append(f"<strong>Active Opportunities.</strong> {opportunities_text}")
else:
    narrative_parts.append(
        f"<strong>Active Opportunities.</strong> {_unavailable('Signal data unavailable.')}"
    )

# ── Risk Assessment ────────────────────────────────────────────────────

risk_text = ""
try:
    if var_data:
        var_95 = abs(float(var_data.get("var_95_1d", 0)))
        exposure = float(var_data.get("total_exposure", 0))
        risk_text = (
            f"Portfolio value-at-risk is ${var_95:,.0f} at the 95% confidence"
            f" level (1-day horizon) on ${exposure:,.0f} total exposure."
        )

        # Find largest risk contributor from positions
        positions = var_data.get("positions", [])
        if positions:
            largest_pos = max(
                positions,
                key=lambda p: abs(
                    float(p.get("contracts", 0))
                    * float(p.get("contract_size", 0))
                    * float(p.get("entry_price", 0))
                ),
            )
            pos_sym = largest_pos.get("commodity_symbol", "")
            pos_type = largest_pos.get("position_type", "")
            pos_name = _INSTRUMENT_NAMES.get(pos_sym, pos_sym)
            risk_text += f" The largest position is the {pos_type} {pos_name} exposure."
except Exception:
    risk_text = ""

if risk_text:
    narrative_parts.append(f"<strong>Risk Assessment.</strong> {risk_text}")
else:
    narrative_parts.append(
        f"<strong>Risk Assessment.</strong> {_unavailable('VaR data unavailable.')}"
    )

# ── Recommended Actions ────────────────────────────────────────────────

recommendations: list[str] = []
try:
    # Rule 1: High-confidence SELL + cold storage building
    if signals and cold_storage:
        sell_signals = [
            s
            for s in signals
            if s.get("direction") == "SELL" and float(s.get("confidence", 0)) >= 0.6
        ]
        for sig in sorted(
            sell_signals,
            key=lambda s: float(s.get("confidence", 0)),
            reverse=True,
        )[:2]:
            sym = sig.get("commodity_symbol", "")
            # Map symbol to cold storage commodity
            cs_map = {"CB": "BUTTER", "CSC": "CHEESE", "BLK": "CHEESE", "DY": "WHEY"}
            cs_commodity = cs_map.get(sym, "")
            if cs_commodity:
                trend = _cold_storage_trend(cold_storage, cs_commodity)
                if trend == "building":
                    product_name = _INSTRUMENT_NAMES.get(sym, sym)
                    conf = float(sig.get("confidence", 0))
                    expires = sig.get("expires_at", "")
                    rec = (
                        f"Lock {product_name} sales at current levels"
                        f" (SELL signal at {conf:.0%} confidence)."
                        f" {cs_commodity.title()} inventory is building,"
                        f" signaling price pressure."
                    )
                    if expires:
                        rec = rec.rstrip(".") + f" Quote valid through {expires}."
                    recommendations.append(rec)
                    if len(recommendations) >= 4:
                        break

    # Rule 2: Bullish drivers on DC + elevated feed costs
    if drivers and feed_index and len(recommendations) < 4:
        dc_drivers = [
            d
            for d in drivers
            if d.get("affected_instrument") == "DC" and d.get("directional_bias") == "bullish"
        ]
        feed_elevated = False
        if feed_index:
            sorted_feed = sorted(
                feed_index,
                key=lambda d: d["observation_date"],
                reverse=True,
            )
            feed_elevated = sorted_feed[0].get("cost_regime") == "elevated"

        if dc_drivers and feed_elevated:
            lead = dc_drivers[0].get("lead_months", 0)
            recommendations.append(
                f"Consider advancing Class III procurement."
                f" Feed cost correlation suggests upward price movement"
                f" within {lead} months."
            )

    # Rule 3: Dislocations with |z_score| > 2.0
    if dislocations and len(recommendations) < 4:
        big_dlocs = [d for d in dislocations if abs(float(d.get("z_score", 0))) > 2.0]
        for dloc in sorted(
            big_dlocs,
            key=lambda d: abs(float(d.get("z_score", 0))),
            reverse=True,
        )[:2]:
            spread = dloc.get("spread_name", "Unknown")
            z = float(dloc.get("z_score", 0))
            action = dloc.get("suggested_action", "")
            rec = f"Monitor {spread} dislocation ({z:.1f} sigma)."
            if action:
                rec += f" {action}"
            recommendations.append(rec)
            if len(recommendations) >= 4:
                break

    # Rule 4: VaR increase
    if var_data and len(recommendations) < 4:
        var_99 = abs(float(var_data.get("var_99_1d", 0)))
        var_95 = abs(float(var_data.get("var_95_1d", 0)))
        if var_99 > 0 and var_95 > 0 and var_99 > var_95 * 2.0:
            recommendations.append(
                f"Review portfolio exposure. Tail risk is elevated"
                f" (99% VaR of ${var_99:,.0f} vs 95% VaR of ${var_95:,.0f})."
            )
except Exception:
    pass

# Render narrative
st.markdown(
    '<div class="narrative">' + "<p>".join(f"<p>{p}</p>" for p in narrative_parts),
    unsafe_allow_html=True,
)

# Render recommendations
if recommendations:
    st.subheader("Recommended Actions")
    rec_items = "".join(f"<li>{r}</li>" for r in recommendations[:4])
    st.markdown(
        f'<ol class="rec-list">{rec_items}</ol></div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        '<p class="unavailable">No actionable recommendations at this time.</p></div>',
        unsafe_allow_html=True,
    )


# ═══════════════════════════════════════════════════════════════════════
# Section 3 - Signal and Driver Dashboard
# ═══════════════════════════════════════════════════════════════════════

st.header("Signals and Drivers")

sig_col, drv_col = st.columns(2)

# ── Active Signals (left) ─────────────────────────────────────────────

with sig_col:
    st.subheader("Active Signals")

    if not signals:
        st.markdown(_unavailable("No active trade signals"), unsafe_allow_html=True)
    else:
        buy_n = sum(1 for s in signals if s["direction"] == "BUY")
        wait_n = sum(1 for s in signals if s["direction"] == "WAIT")
        sell_n = sum(1 for s in signals if s["direction"] == "SELL")

        st.markdown(
            f'<span style="background:{_TEAL};color:white;padding:3px 12px;'
            f'border-radius:4px;font-weight:bold;margin-right:6px;font-size:13px">'
            f"BUY {buy_n}</span>"
            f'<span style="background:{_GRAY};color:white;padding:3px 12px;'
            f'border-radius:4px;font-weight:bold;margin-right:6px;font-size:13px">'
            f"WAIT {wait_n}</span>"
            f'<span style="background:{_CORAL};color:white;padding:3px 12px;'
            f'border-radius:4px;font-weight:bold;font-size:13px">'
            f"SELL {sell_n}</span>",
            unsafe_allow_html=True,
        )

        st.markdown("")

        top_signals = sorted(
            signals,
            key=lambda s: float(s.get("confidence", 0)),
            reverse=True,
        )[:3]

        for sig in top_signals:
            direction = sig["direction"]
            conf = float(sig.get("confidence", 0))
            conf_pct = int(conf * 100)
            color = _DIRECTION_COLORS.get(direction, _GRAY)
            rationale = sig.get("rationale", "")
            if len(rationale) > 90:
                rationale = rationale[:87] + "..."
            expires = sig.get("expires_at", "")
            expiry_html = ""
            if expires:
                expiry_html = (
                    f'<span style="font-size:11px;color:{_GRAY};float:right">'
                    f"Expires: {expires}</span>"
                )

            # Confidence bar
            bar_width = max(conf_pct, 5)
            bar_html = (
                f'<div style="background:#e5e7eb;border-radius:3px;height:6px;'
                f"width:100px;display:inline-block;vertical-align:middle;"
                f'margin-left:6px">'
                f'<div style="background:{color};border-radius:3px;height:6px;'
                f'width:{bar_width}px"></div></div>'
            )

            st.markdown(
                f'<div style="border-left:3px solid {color};padding:8px 12px;'
                f'margin:6px 0;border-radius:0 4px 4px 0">'
                f"<strong>{sig['commodity_symbol']}</strong> "
                f'<span style="color:{color};font-weight:bold">{direction}</span> '
                f'<span style="color:{_GRAY};font-size:12px">{conf_pct}%</span>'
                f"{bar_html}{expiry_html}<br/>"
                f'<span style="font-size:12px;color:{_GRAY}">{rationale}</span>'
                f"</div>",
                unsafe_allow_html=True,
            )

# ── Market Drivers (right) ────────────────────────────────────────────

with drv_col:
    st.subheader("Market Drivers")

    if not drivers:
        st.markdown(_unavailable("No market driver data"), unsafe_allow_html=True)
    else:
        top_drivers = sorted(
            drivers,
            key=lambda d: abs(float(d.get("correlation", 0))),
            reverse=True,
        )[:4]

        for drv in top_drivers:
            name = drv.get("driver", "Unknown")
            instrument = drv.get("affected_instrument", "")
            bias = drv.get("directional_bias", "neutral")
            corr = float(drv.get("correlation", 0))
            lead = drv.get("lead_months", 0)
            bias_color = _BIAS_COLORS.get(bias, _GRAY)

            # Correlation bar (scaled: 0 to 1.0 -> 0 to 100px)
            bar_width = int(min(abs(corr), 1.0) * 100)
            bar_html = (
                f'<div style="background:#e5e7eb;border-radius:3px;height:6px;'
                f"width:100px;display:inline-block;vertical-align:middle;"
                f'margin-left:6px">'
                f'<div style="background:{bias_color};border-radius:3px;height:6px;'
                f'width:{bar_width}px"></div></div>'
            )

            bias_badge = (
                f'<span style="background:{bias_color};color:white;padding:1px 8px;'
                f'border-radius:3px;font-size:11px;font-weight:bold">'
                f"{bias.upper()}</span>"
            )

            st.markdown(
                f'<div style="border-left:3px solid {bias_color};padding:8px 12px;'
                f'margin:6px 0;border-radius:0 4px 4px 0">'
                f"<strong>{name}</strong> {bias_badge}<br/>"
                f'<span style="font-size:12px;color:{_GRAY}">'
                f"Affects {instrument} | r={corr:.2f} {bar_html}"
                f" | Lead: {lead}mo</span></div>",
                unsafe_allow_html=True,
            )


# ═══════════════════════════════════════════════════════════════════════
# Section 4 - Key Charts
# ═══════════════════════════════════════════════════════════════════════

st.header("Key Charts")

chart_l, chart_r = st.columns(2)

with chart_l:
    if curve_data and curve_data.get("points"):
        fig_curve = compact_forward_curve_chart(
            curve_data["points"],
            curve_data["commodity_symbol"],
            curve_data["as_of_date"],
        )
        st.plotly_chart(fig_curve, use_container_width=True)
    else:
        st.markdown(_unavailable("Forward curve data unavailable"), unsafe_allow_html=True)

with chart_r:
    if crush_data_90d:
        crush_sorted = sorted(crush_data_90d, key=lambda d: d["settlement_date"])
        fig_crush = compact_crush_margin_chart(crush_sorted)
        st.plotly_chart(fig_crush, use_container_width=True)
    else:
        st.markdown(_unavailable("Crush margin data unavailable"), unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════
# Section 5 - Quick Links
# ═══════════════════════════════════════════════════════════════════════

st.header("Explore")

link_l, link_m, link_r, link_x = st.columns(4)

with link_l:
    st.markdown("**Market Data**")
    st.page_link("pages/1_Forward_Curves.py", label="Forward Curves")
    st.page_link("pages/2_Historical_Comparison.py", label="Historical Comparison")
    st.page_link("pages/12_Spot_Prices.py", label="Spot Prices")

with link_m:
    st.markdown("**Analytics**")
    st.page_link("pages/3_Crush_Margins.py", label="Crush Margins")
    st.page_link("pages/4_Seasonality.py", label="Seasonality")
    st.page_link("pages/10_Feed_Costs.py", label="Feed Costs")
    st.page_link("pages/11_Cold_Storage.py", label="Cold Storage")

with link_r:
    st.markdown("**Intelligence**")
    st.page_link("pages/6_Trade_Signals.py", label="Trade Signals")
    st.page_link("pages/7_Dislocations.py", label="Dislocations")
    st.page_link("pages/13_Market_Drivers.py", label="Market Drivers")

with link_x:
    st.markdown("**Risk**")
    st.page_link("pages/8_Risk_Dashboard.py", label="Portfolio Risk")
    st.page_link("pages/9_Pricing.py", label="Product Pricing")
    st.page_link("pages/5_Data_Quality.py", label="Data Quality")
