"""Product pricing scenario page."""

import streamlit as st

from dashboard.api_client import calculate_pricing, fetch_pricing_scenarios

st.header("Product Pricing")
st.caption(
    "Cost-based selling prices for dairy products using forward curve data "
    "and configurable margin targets. Quotes include validity windows that "
    "shorten when markets are volatile."
)

# ── Current Quotes ──────────────────────────────────────────────────────

st.subheader("Current Quotes")

try:
    scenarios = fetch_pricing_scenarios()
except Exception as exc:
    st.error(f"Failed to load pricing scenarios: {exc}")
    st.stop()

if not scenarios:
    st.info("No pricing scenarios available. Run the dbt pipeline to generate results.")
    st.stop()

PRODUCT_LABELS = {
    "butter": "Butter",
    "cheddar_cheese": "Cheddar Cheese",
    "dry_whey": "Dry Whey",
    "nfdm": "NFDM",
}

TREND_ICONS = {"rising": "\u2191", "falling": "\u2193", "stable": "\u2192"}

for scenario in scenarios:
    product = scenario["product"]
    label = PRODUCT_LABELS.get(product, product)
    quote = float(scenario["recommended_quote"])
    milk_cost = float(scenario["milk_cost_per_lb"])
    proc_cost = float(scenario["processing_cost_per_lb"])
    total_cost = float(scenario["total_cost_per_lb"])
    margin_pct = float(scenario["target_margin_pct"])
    margin_dollars = quote - total_cost
    valid_days = scenario["quote_valid_days"]
    trend = scenario["cost_trend"]
    spot = float(scenario["current_spot_proxy"])
    fwd_3mo = scenario.get("forward_3mo")

    # Validity color
    if valid_days > 7:
        validity_color = "#10b981"
    elif valid_days >= 3:
        validity_color = "#f59e0b"
    else:
        validity_color = "#ef4444"

    with st.container(border=True):
        header_col, quote_col = st.columns([2, 1])
        with header_col:
            st.subheader(label)
        with quote_col:
            st.markdown(
                f'<div style="text-align:right;padding:4px 0">'
                f'<div style="font-size:14px;color:#6b7280">Recommended Quote</div>'
                f'<div style="font-size:28px;font-weight:bold;color:#10b981">'
                f"${quote:.4f}/lb</div></div>",
                unsafe_allow_html=True,
            )

        # Cost breakdown
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Milk cost", f"${milk_cost:.4f}/lb")
        c2.metric("Processing cost", f"${proc_cost:.4f}/lb")
        c3.metric("Total cost", f"${total_cost:.4f}/lb")
        c4.metric("Margin/unit", f"${margin_dollars:.4f}")

        # Market context and validity
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Target margin", f"{margin_pct:.0%}")
        m2.markdown(
            f'<div style="font-size:14px;color:#6b7280">Quote validity</div>'
            f'<div style="font-size:20px;font-weight:bold;color:{validity_color}">'
            f"Valid for {valid_days} day{'s' if valid_days != 1 else ''}</div>",
            unsafe_allow_html=True,
        )
        m3.metric("Cost trend", f"{trend.title()} {TREND_ICONS.get(trend, '')}")
        fwd_text = f"${float(fwd_3mo):.4f}" if fwd_3mo else "N/A"
        m4.metric("3-mo forward", fwd_text)

# ── What-If Calculator ──────────────────────────────────────────────────

st.divider()
st.subheader("What-If Calculator")
st.caption("Adjust parameters to see how different margin targets and costs affect pricing.")

col_input1, col_input2 = st.columns(2)
with col_input1:
    selected_product = st.selectbox(
        "Product",
        list(PRODUCT_LABELS.keys()),
        format_func=lambda x: PRODUCT_LABELS[x],
    )
    target_margin = st.slider("Target margin (%)", min_value=5, max_value=40, value=15, step=1)

with col_input2:
    proc_cost_input = st.number_input(
        "Processing cost ($/lb)",
        min_value=0.01,
        max_value=5.0,
        value=0.25,
        step=0.01,
        format="%.2f",
    )
    volume_input = st.number_input(
        "Volume (lbs)",
        min_value=1000,
        max_value=1000000,
        value=40000,
        step=1000,
    )

try:
    calc_result = calculate_pricing(
        product=selected_product,
        target_margin_pct=target_margin / 100.0,
        processing_cost_per_lb=proc_cost_input,
        volume_lbs=volume_input,
    )

    calc_quote = float(calc_result["recommended_quote"])
    calc_cost = float(calc_result["total_cost_per_lb"])
    calc_margin_dollars = calc_quote - calc_cost
    total_revenue = calc_quote * volume_input
    total_margin = calc_margin_dollars * volume_input

    r1, r2, r3 = st.columns(3)
    r1.markdown(
        f'<div style="text-align:center;padding:20px;background:#f0fdf4;border-radius:8px">'
        f'<div style="font-size:14px;color:#6b7280">Recommended Quote</div>'
        f'<div style="font-size:28px;font-weight:bold;color:#10b981">'
        f"${calc_quote:.4f}/lb</div></div>",
        unsafe_allow_html=True,
    )
    r2.markdown(
        f'<div style="text-align:center;padding:20px;background:#eff6ff;border-radius:8px">'
        f'<div style="font-size:14px;color:#6b7280">Total Revenue</div>'
        f'<div style="font-size:28px;font-weight:bold;color:#3b82f6">'
        f"${total_revenue:,.0f}</div></div>",
        unsafe_allow_html=True,
    )
    r3.markdown(
        f'<div style="text-align:center;padding:20px;background:#fffbeb;border-radius:8px">'
        f'<div style="font-size:14px;color:#6b7280">Margin Dollars</div>'
        f'<div style="font-size:28px;font-weight:bold;color:#f59e0b">'
        f"${total_margin:,.0f}</div></div>",
        unsafe_allow_html=True,
    )

    # Sensitivity table: show quotes at 10%, 15%, 20%, 25% margins
    st.markdown("**Margin Sensitivity**")
    sensitivity_rows = []
    for pct in [10, 15, 20, 25]:
        try:
            sens = calculate_pricing(
                product=selected_product,
                target_margin_pct=pct / 100.0,
                processing_cost_per_lb=proc_cost_input,
                volume_lbs=volume_input,
            )
            sens_quote = float(sens["recommended_quote"])
            sens_revenue = sens_quote * volume_input
            sensitivity_rows.append(
                {
                    "Margin %": f"{pct}%",
                    "Quote ($/lb)": f"${sens_quote:.4f}",
                    "Revenue": f"${sens_revenue:,.0f}",
                    "Margin $/unit": f"${sens_quote - float(sens['total_cost_per_lb']):.4f}",
                }
            )
        except Exception:
            sensitivity_rows.append(
                {
                    "Margin %": f"{pct}%",
                    "Quote ($/lb)": "N/A",
                    "Revenue": "N/A",
                    "Margin $/unit": "N/A",
                }
            )

    st.table(sensitivity_rows)

except Exception as exc:
    st.error(f"Calculation failed: {exc}")
