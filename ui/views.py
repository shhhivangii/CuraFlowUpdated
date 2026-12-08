"""CuraFlow page view renderers across all CuraFlow workspaces."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict

import altair as alt
import pandas as pd
import streamlit as st

from medisync.config import FACILITIES, PALETTE
from medisync.expiry import analyze_expiry_risk
from medisync.forecasting import project_stock_trajectory
from medisync.insights import answer_supply_query, generate_decision_insights
from medisync.procurement import compute_procurement_plan
from medisync.redistribution import generate_redistribution_plan
from medisync.security import escape_html, sanitize_dataframe_for_csv, validate_uploaded_csv
from medisync.simulator import run_what_if_simulation
from ui.styles import (
    expiry_pill_html,
    format_status_label,
    render_insight_card,
    stock_pill_html,
)


def _section_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div style="margin-bottom:10px;">
          <div style="font-size:21px;font-weight:800;color:{PALETTE['deep_navy']};letter-spacing:-0.3px;">{escape_html(title)}</div>
          <div style="font-size:13.5px;color:{PALETTE['muted']};margin-top:2px;">{escape_html(subtitle)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_challenge_alignment() -> None:
    """Show how CuraFlow addresses the published last-mile healthcare challenge."""
    st.title("Challenge Alignment")
    st.write(
        "CuraFlow addresses the PromptWars challenge: prevent essential medicine stockouts "
        "by making inventory visible, forecasting demand, and coordinating supply actions."
    )
    st.caption(
        "The demonstration uses synthetic facility and consumption data. Recommendations are "
        "decision support and require authorized pharmacist/logistics review."
    )

    requirements = [
        (
            "1. Predictive stockout intelligence",
            "Uses 90-day consumption history, current stock, demand trends, and replenishment lead times "
            "to estimate stockout timing and flag lead-time breaches.",
            "Stockout Forecasting",
        ),
        (
            "2. Medicine expiry intelligence",
            "Ranks batches using FEFO and estimates expected consumption, excess units, and value at risk "
            "so teams can act before stock expires.",
            "Expiry Intelligence",
        ),
        (
            "3. Smart resource redistribution",
            "Matches facility shortages to donor surplus while checking expiry, shelf life on arrival, "
            "cold-chain capability, transit time, and donor safety stock.",
            "Redistribution Centre",
        ),
        (
            "4. Intelligent procurement planning",
            "Calculates safety stock, reorder points, transfer offsets, target coverage, and suggested "
            "purchase quantities from demand and supplier lead times.",
            "Procurement Planning",
        ),
        (
            "5. Explainable AI decision intelligence",
            "Shows why a risk exists, which medicine/facility is affected, and the recommended action; "
            "optional Gemini wording falls back to a deterministic rules engine.",
            "AI Insights",
        ),
    ]

    for title, description, destination in requirements:
        with st.container(border=True):
            st.subheader(title)
            st.write(description)
            st.caption(f"Explore this in: {destination}")

    st.subheader("End-to-end demonstration")
    st.write(
        "Start with the network risk overview, inspect a stockout forecast, review expiry and "
        "redistribution options, then compare procurement recommendations and their explanations. "
        "Use What-if Simulator to show how demand surges or supplier delays change the risk picture."
    )


def render_overview(
    inventory: pd.DataFrame,
    facilities_df: pd.DataFrame,
    forecasts: pd.DataFrame,
    expiry_df: pd.DataFrame,
    redistribution_df: pd.DataFrame,
) -> None:
    """Render the Network Overview dashboard, facility map, and priority queue."""
    _section_header(
        "Network Overview",
        "Real-time visibility across last-mile healthcare facilities: stockout risk, expiry alerts, and redistribution impact.",
    )

    approved_ids = st.session_state.get("approved_transfers", set())
    total_meds = int(inventory["Medicine"].nunique())
    at_risk_7d = int((forecasts["Predicted Stockout (days)"] <= 7).sum()) if not forecasts.empty else 0
    expiring_30d = int((expiry_df["Days to Expiry"] <= 30).sum()) if not expiry_df.empty else 0
    suggested_trf = len(redistribution_df)
    wastage_saved = int(redistribution_df["Wastage Saved (₹)"].sum()) if not redistribution_df.empty else 0

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Facilities Active", int(inventory["Facility"].nunique()))
    c2.metric("Medicines Tracked", total_meds, help="Distinct essential medicines monitored across batches.")
    c3.metric(
        "Stockout Risk (≤7d)",
        at_risk_7d,
        delta=f"{int(forecasts['Lead Time Breach'].sum())} lead-time breaches" if not forecasts.empty else None,
        delta_color="inverse",
    )
    c4.metric("Expiring Soon (≤30d)", expiring_30d)
    c5.metric(
        "Suggested Transfers",
        suggested_trf,
        delta=f"₹{wastage_saved:,} preventable • {len(approved_ids)} approved",
    )

    left, right = st.columns([1.45, 1])
    with left:
        with st.container(border=True):
            st.markdown("#### Stock Distribution by Facility & Health")
            fac_status = inventory.groupby(["Facility", "Stock Status"], as_index=False)["Stock"].sum()
            color_scale = alt.Scale(
                domain=["Healthy", "Low", "Critical"],
                range=[PALETTE["healthy"], PALETTE["steel_blue"], PALETTE["critical"]],
            )
            chart = (
                alt.Chart(fac_status)
                .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
                .encode(
                    x=alt.X(
                        "Facility:N",
                        sort="-y",
                        title="Healthcare Facility",
                        axis=alt.Axis(labelAngle=-35, labelLimit=145),
                    ),
                    y=alt.Y("Stock:Q", title="Total Units in Stock"),
                    color=alt.Color("Stock Status:N", scale=color_scale, title="Status"),
                    tooltip=["Facility", "Stock Status", "Stock"],
                )
                .properties(height=300, description="Stacked bars compare total medicine stock by facility and stock-health category.")
            )
            st.altair_chart(chart, width="stretch")

    with right:
        with st.container(border=True):
            st.markdown("#### Facility Network Map")
            if not facilities_df.empty and not forecasts.empty:
                risk_by_fac = (
                    forecasts.assign(_high=(forecasts["Risk Level"] == "High").astype(int))
                    .groupby("Facility", as_index=False)
                    .agg(High_Risks=("_high", "sum"), Total_Stock=("Total Stock", "sum"))
                )
                map_df = facilities_df.merge(risk_by_fac, on="Facility", how="left").fillna(0)
                map_df["Color"] = map_df["High_Risks"].apply(
                    lambda x: PALETTE["critical"]
                    if x >= 2
                    else (PALETTE["warning"] if x == 1 else PALETTE["healthy"])
                )
                map_df["MarkerSize"] = (map_df["Total_Stock"].clip(lower=60) * 1.4).astype(float)
                st.map(
                    map_df,
                    latitude="Latitude",
                    longitude="Longitude",
                    size="MarkerSize",
                    color="Color",
                    height=265,
                )
                map_access_table = map_df[["Facility", "High_Risks", "Total_Stock"]].rename(
                    columns={"High_Risks": "High-risk", "Total_Stock": "Stock units"}
                )
                map_access_table["High-risk"] = map_access_table["High-risk"].astype(int)
                map_access_table["Stock units"] = map_access_table["Stock units"].astype(int)
                st.dataframe(
                    map_access_table,
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "Facility": st.column_config.TextColumn("Facility", width="medium"),
                        "High-risk": st.column_config.NumberColumn("High-risk", width="small"),
                        "Stock units": st.column_config.NumberColumn("Stock units", width="small"),
                    },
                )
                st.caption("Marker size = facility stock; red = ≥2 high-risk shortages, amber = 1, green = healthy.")

    with st.container(border=True):
        st.markdown("#### Priority Attention Queue")
        if not forecasts.empty:
            priority = forecasts[forecasts["Risk Level"].isin(["High", "Medium"])].copy()
            if priority.empty:
                st.success("All monitored facility-medicine pairs are currently within healthy coverage.")
            else:
                priority["Risk"] = priority["Risk Level"].map(format_status_label)
                st.dataframe(
                    priority[
                        [
                            "Medicine",
                            "Facility",
                            "Total Stock",
                            "Minimum Stock",
                            "Forecast Demand",
                            "Predicted Stockout (days)",
                            "Lead Time (days)",
                            "Risk",
                        ]
                    ],
                    width="stretch",
                    hide_index=True,
                )


def _render_inventory_table_card(df: pd.DataFrame) -> None:
    """Render the CareVix-style large white inventory table card with coloured pill badges."""
    if df.empty:
        st.markdown(
            '<div class="cf-card"><div class="cf-card-title">Medicine Inventory</div>'
            '<p style="color:#7A8798;margin-top:8px;">No medicine batches match your current filters.</p></div>',
            unsafe_allow_html=True,
        )
        return

    # Aggregate to Medicine + Facility view while surfacing batch count and nearest expiry
    grouped = (
        df.sort_values("Days to Expiry")
        .groupby(["Medicine", "Facility"], as_index=False)
        .agg(
            Category=("Category", "first"),
            Total_Stock=("Stock", "sum"),
            Minimum_Stock=("Minimum Stock", "max"),
            Nearest_Expiry=("Expiry Date", "min"),
            Days_to_Expiry=("Days to Expiry", "min"),
            Batch_Count=("Batch", "count"),
            Batches=("Batch", lambda s: ", ".join(list(s)[:2]) + ("…" if len(s) > 2 else "")),
            Cold_Chain=("Cold Chain", "max"),
        )
    )
    grouped["Status"] = [
        "Critical" if s < m else ("Low" if s < m * 1.5 else "Healthy")
        for s, m in zip(grouped["Total_Stock"], grouped["Minimum_Stock"])
    ]
    # Sort Critical first, then nearest expiry
    rank_map = {"Critical": 0, "Low": 1, "Healthy": 2}
    grouped["_rank"] = grouped["Status"].map(rank_map)
    grouped = grouped.sort_values(["_rank", "Days_to_Expiry", "Medicine"]).drop(columns=["_rank"]).reset_index(drop=True)

    rows_html = []
    for _, row in grouped.iterrows():
        cold_tag = ' &nbsp;<span class="cf-pill cf-pill-blue">❄ Cold Chain</span>' if bool(row["Cold_Chain"]) else ""
        med_cell = (
            f'<div class="cf-med-name">{escape_html(row["Medicine"])}{cold_tag}</div>'
            f'<div class="cf-med-meta">{int(row["Batch_Count"])} batch(es): {escape_html(row["Batches"])}</div>'
        )
        stock_cell = stock_pill_html(str(row["Status"]), int(row["Total_Stock"]))
        exp_cell = expiry_pill_html(row["Nearest_Expiry"], int(row["Days_to_Expiry"]))
        action_hint = (
            '<span class="cf-action-chip">Inspect</span>'
            + (
                '<span class="cf-action-chip">Reorder</span>'
                if row["Status"] == "Critical"
                else ('<span class="cf-action-chip">FEFO</span>' if int(row["Days_to_Expiry"]) <= 30 else '<span class="cf-action-chip">Forecast</span>')
            )
        )
        rows_html.append(
            "<tr>"
            f"<td>{med_cell}</td>"
            f"<td>{escape_html(row['Category'])}</td>"
            f"<td>{stock_cell}</td>"
            f"<td>{int(row['Minimum_Stock']):,} units</td>"
            f"<td>{escape_html(row['Facility'])}</td>"
            f"<td>{exp_cell}</td>"
            f"<td>{action_hint}</td>"
            "</tr>"
        )

    table_html = (
        '<div class="cf-card">'
        '<div class="cf-card-header">'
        '<div><div class="cf-card-title">Pharmacy Inventory Ledger</div>'
        f'<div class="cf-card-sub">Showing {len(grouped)} medicine-facility line(s) across {len(df)} batch(es)</div></div>'
        '<div>'
        '<span class="cf-pill cf-pill-red">Critical</span> '
        '<span class="cf-pill cf-pill-blue">Normal / Low</span> '
        '<span class="cf-pill cf-pill-amber">Approaching Expiry</span> '
        '<span class="cf-pill cf-pill-green">Healthy</span>'
        '</div>'
        '</div>'
        '<div class="cf-table-wrap">'
        '<table class="cf-table" aria-label="Medicine inventory table">'
        '<thead><tr>'
        '<th scope="col">Medicine Name</th>'
        '<th scope="col">Category</th>'
        '<th scope="col">Total Stock</th>'
        '<th scope="col">Minimum Stock</th>'
        '<th scope="col">Facility</th>'
        '<th scope="col">Nearest Expiry</th>'
        '<th scope="col">Actions</th>'
        '</tr></thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '</table>'
        '</div>'
        '</div>'
    )
    st.markdown(table_html, unsafe_allow_html=True)


def render_inventory(inventory: pd.DataFrame) -> None:
    """Render CareVix-structured Medicine Inventory page with filters, actions, and white table card."""
    _section_header(
        "Medicine Inventory",
        "Search batches, inspect facility stock health, add incoming deliveries, or export compliance reports.",
    )

    # Row 1: Search (left), Category, Stock Status, AI Insights button, Add Stock button (right)
    r1_c1, r1_c2, r1_c3, r1_c4, r1_c5 = st.columns([2.3, 1.15, 1.15, 0.95, 0.95])
    with r1_c1:
        search = st.text_input(
            "Search medicines",
            placeholder="Search by medicine name or batch ID...",
        )
    with r1_c2:
        category = st.selectbox(
            "Category",
            ["All categories"] + sorted(inventory["Category"].unique()),
        )
    with r1_c3:
        stock_filter = st.selectbox(
            "Stock status",
            ["All stock statuses", "Critical", "Low", "Healthy"],
        )
    with r1_c4:
        if st.button("✨ AI Insights", width="stretch", key="inv_ai_btn"):
            st.session_state["active_page"] = "AI Insights"
            st.rerun()
    with r1_c5:
        if st.button("+ Add Stock", width="stretch", key="inv_add_btn"):
            st.session_state["show_add_stock"] = not st.session_state.get("show_add_stock", False)

    # Row 2: Facility, Batch/Expiry filter, Storage, Export Report button
    r2_c1, r2_c2, r2_c3, r2_c4 = st.columns([1.4, 1.4, 1.1, 1.0])
    with r2_c1:
        facility = st.selectbox(
            "Facility",
            ["All facilities"] + sorted(inventory["Facility"].unique()),
        )
    with r2_c2:
        expiry_filter = st.selectbox(
            "Batch expiry filter",
            ["All batches", "Expiring soon", "Expired", "Valid"],
        )
    with r2_c3:
        cold_filter = st.selectbox(
            "Storage type",
            ["All storage", "Cold Chain Only", "Ambient Only"],
        )

    df = inventory.copy()
    if search:
        mask = df["Medicine"].str.contains(search, case=False, na=False) | df["Batch"].str.contains(
            search, case=False, na=False
        )
        df = df[mask]
    if category != "All categories":
        df = df[df["Category"] == category]
    if stock_filter != "All stock statuses":
        df = df[df["Stock Status"] == stock_filter]
    if facility != "All facilities":
        df = df[df["Facility"] == facility]
    if expiry_filter != "All batches":
        df = df[df["Expiry Status"] == expiry_filter]
    if cold_filter == "Cold Chain Only":
        df = df[df["Cold Chain"]]
    elif cold_filter == "Ambient Only":
        df = df[~df["Cold Chain"]]

    with r2_c4:
        safe_csv = sanitize_dataframe_for_csv(df).to_csv(index=False).encode("utf-8")
        st.download_button(
            "↓ Export Report",
            safe_csv,
            "curaflow_inventory_report.csv",
            "text/csv",
            width="stretch",
        )

    # Interactive Add Stock Drawer
    if st.session_state.get("show_add_stock", False):
        with st.container(border=True):
            st.markdown("#### Add Incoming Medicine Batch")
            with st.form("add_stock_form", clear_on_submit=True):
                ac1, ac2, ac3, ac4 = st.columns(4)
                med_name = ac1.text_input("Medicine Name", value="Paracetamol 500 mg")
                med_cat = ac2.selectbox("Category", sorted(inventory["Category"].unique()))
                med_fac = ac3.selectbox("Facility", sorted(FACILITIES.keys()))
                batch_id = ac4.text_input("Batch ID", value=f"B-NEW-{len(st.session_state.get('added_batches', []))+1:02d}")

                bc1, bc2, bc3, bc4, bc5 = st.columns(5)
                add_qty = bc1.number_input("Quantity (units)", min_value=1, max_value=10000, value=60, step=5)
                min_qty = bc2.number_input("Minimum Stock", min_value=1, max_value=5000, value=35, step=5)
                daily_dem = bc3.number_input("Est. Daily Demand", min_value=0.1, max_value=500.0, value=4.5, step=0.5)
                lead_days = bc4.number_input("Lead Time (days)", min_value=1, max_value=90, value=10, step=1)
                exp_date = bc5.date_input("Expiry Date", value=date.today() + timedelta(days=180))

                cc1, cc2, cc3 = st.columns([1, 1, 2])
                unit_cost = cc1.number_input("Unit Cost (₹)", min_value=1, max_value=10000, value=18)
                cold_req = cc2.checkbox("Requires Cold Chain", value=False)
                submitted = cc3.form_submit_button("Save Batch to Inventory")

                if submitted:
                    if not med_name.strip() or not batch_id.strip():
                        st.error("Medicine Name and Batch ID are required.")
                    else:
                        new_row = {
                            "Medicine": med_name.strip(),
                            "Category": med_cat,
                            "Facility": med_fac,
                            "Batch": batch_id.strip(),
                            "Stock": int(add_qty),
                            "Minimum Stock": int(min_qty),
                            "Daily Demand": float(daily_dem),
                            "Lead Time (days)": int(lead_days),
                            "Expiry Date": exp_date,
                            "Unit Cost (₹)": int(unit_cost),
                            "Cold Chain": bool(cold_req),
                        }
                        st.session_state.setdefault("added_batches", []).append(new_row)
                        st.session_state["show_add_stock"] = False
                        st.success(f"Added {int(add_qty)} units of {med_name.strip()} ({batch_id.strip()}) to {med_fac}.")
                        st.rerun()

    # Large white inventory table card
    _render_inventory_table_card(df)

    # Quick Row Action + CSV Upload expander
    q1, q2 = st.columns([1.4, 1])
    with q1:
        if not df.empty:
            with st.container(border=True):
                st.markdown("##### Quick Row Action")
                qc1, qc2, qc3 = st.columns([2, 1, 1])
                med_options = sorted(df["Medicine"].unique())
                sel_med = qc1.selectbox("Select medicine to inspect", med_options)
                if qc2.button("📈 Forecast", width="stretch", key="inv_go_fc"):
                    st.session_state["inspect_medicine"] = sel_med
                    st.session_state["active_page"] = "Stockout Forecasting"
                    st.rerun()
                if qc3.button("🔄 Transfer", width="stretch", key="inv_go_trf"):
                    st.session_state["active_page"] = "Redistribution Centre"
                    st.rerun()
    with q2:
        with st.expander("Upload Custom Inventory CSV", expanded=False):
            st.caption(
                "Required columns: Medicine, Category, Facility, Batch, Stock, Minimum Stock, "
                "Daily Demand, Lead Time (days), Expiry Date (YYYY-MM-DD), Unit Cost (₹)."
            )
            uploaded = st.file_uploader("Upload CSV (max 2 MB)", type=["csv"], accept_multiple_files=False)
            if uploaded is not None:
                ok, msg, parsed = validate_uploaded_csv(uploaded.getvalue())
                if ok and parsed is not None:
                    st.session_state["custom_inventory"] = parsed
                    st.success(f"{msg} Active dataset updated.")
                else:
                    st.error(msg)
            if "custom_inventory" in st.session_state and st.button("Revert to Simulated Data"):
                del st.session_state["custom_inventory"]
                st.rerun()


def render_forecasting(forecasts: pd.DataFrame, history: pd.DataFrame) -> None:
    """Render Predictive Stockout Intelligence with 90-day consumption & 30-day depletion chart."""
    _section_header(
        "Stockout Forecasting",
        "EWMA and trend-adjusted consumption forecasting to detect stockouts before supplier lead times are breached.",
    )
    if forecasts.empty:
        st.info("No forecast data available.")
        return

    high_cnt = int((forecasts["Risk Level"] == "High").sum())
    med_cnt = int((forecasts["Risk Level"] == "Medium").sum())
    breach_cnt = int(forecasts["Lead Time Breach"].sum())
    avg_cover = float(forecasts["Predicted Stockout (days)"].clip(upper=180).mean())

    a, b, c, d = st.columns(4)
    a.metric("High-Risk Pairs", high_cnt)
    b.metric("Medium-Risk Pairs", med_cnt)
    c.metric("Lead-Time Breaches", breach_cnt, help="Stock runs out before a new supplier order can arrive.")
    d.metric("Avg Days Cover", f"{avg_cover:.1f}d")

    with st.container(border=True):
        st.markdown("#### Consumption Trend & 30-Day Depletion Forecast")
        col1, col2 = st.columns(2)
        meds = sorted(forecasts["Medicine"].unique())
        preselected = st.session_state.get("inspect_medicine", meds[0])
        default_idx = meds.index(preselected) if preselected in meds else 0
        with col1:
            selected_med = st.selectbox("Select Medicine", meds, index=default_idx)
        facs = sorted(forecasts[forecasts["Medicine"] == selected_med]["Facility"].unique())
        with col2:
            selected_fac = st.selectbox("Select Facility", facs, index=0)

        row = forecasts[(forecasts["Medicine"] == selected_med) & (forecasts["Facility"] == selected_fac)].iloc[0]

        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            st.caption(f"90-Day Historical Consumption — {selected_med} @ {selected_fac}")
            sub_hist = history[(history["Medicine"] == selected_med) & (history["Facility"] == selected_fac)].copy()
            if not sub_hist.empty:
                sub_hist["Date"] = pd.to_datetime(sub_hist["Date"])
                sub_hist["7d Rolling Avg"] = sub_hist["Units Consumed"].rolling(7, min_periods=1).mean().round(2)
                base = alt.Chart(sub_hist).encode(x=alt.X("Date:T", title="Date"))
                bars = base.mark_bar(opacity=0.35, color=PALETTE["pale_blue"]).encode(
                    y=alt.Y("Units Consumed:Q", title="Daily Units"),
                    tooltip=["Date:T", "Units Consumed:Q"],
                )
                line = base.mark_line(color=PALETTE["dark_blue"], strokeWidth=2.5).encode(
                    y="7d Rolling Avg:Q",
                    tooltip=["Date:T", "7d Rolling Avg:Q"],
                )
                st.altair_chart((bars + line).properties(height=260, description="Daily medicine use is shown as bars with a seven-day rolling average line."), width="stretch")
            else:
                st.info("Historical daily series unavailable for custom CSV; forecasting uses baseline daily demand.")

        with chart_col2:
            st.caption(
                f"30-Day Projected Stock Depletion (Forecast: {row['Forecast Demand']}/day, Trend: {row['Demand Trend (%)']:+.1f}%)"
            )
            proj = project_stock_trajectory(
                current_stock=int(row["Total Stock"]),
                forecast_demand=float(row["Forecast Demand"]),
                std_dev=float(row["Demand StdDev"]),
                horizon_days=30,
            )
            proj["Date"] = pd.to_datetime(proj["Date"])
            proj["Minimum Threshold"] = int(row["Minimum Stock"])
            p_base = alt.Chart(proj).encode(x=alt.X("Date:T", title="Forecast Date"))
            band = p_base.mark_area(opacity=0.25, color=PALETTE["pale_blue"]).encode(
                y="Conservative Lower:Q",
                y2="Optimistic Upper:Q",
            )
            main_line = p_base.mark_line(color=PALETTE["dark_blue"], strokeWidth=2.5).encode(
                y=alt.Y("Projected Stock:Q", title="Projected Units"),
                tooltip=["Date:T", "Projected Stock:Q", "Conservative Lower:Q"],
            )
            min_rule = p_base.mark_line(color=PALETTE["critical"], strokeDash=[5, 4]).encode(y="Minimum Threshold:Q")
            st.altair_chart((band + main_line + min_rule).properties(height=260, description="Projected inventory with conservative and optimistic bounds and a minimum-stock threshold."), width="stretch")

    with st.container(border=True):
        st.markdown("#### Full Facility-Medicine Forecast Matrix")
        table = forecasts.copy()
        table["Risk"] = table["Risk Level"].map(format_status_label)
        st.dataframe(
            table[
                [
                    "Medicine",
                    "Facility",
                    "Total Stock",
                    "Minimum Stock",
                    "7d Avg Demand",
                    "Forecast Demand",
                    "Demand Trend (%)",
                    "Predicted Stockout (days)",
                    "Conservative Stockout (days)",
                    "Predicted Stockout Date",
                    "Lead Time (days)",
                    "Lead Time Breach",
                    "Risk",
                ]
            ],
            width="stretch",
            hide_index=True,
        )


def render_expiry(inventory: pd.DataFrame, forecasts: pd.DataFrame, default_horizon: int) -> None:
    """Render Medicine Expiry Intelligence with FEFO wastage analysis."""
    _section_header(
        "Expiry Intelligence",
        "Identify batches approaching expiry, prioritize FEFO dispensing, and quantify preventable wastage.",
    )
    horizon = st.slider(
        "Expiry warning horizon (days)",
        min_value=14,
        max_value=90,
        value=int(default_horizon),
        step=1,
        help="Batches expiring within this window are flagged for FEFO action or redistribution.",
    )
    df = analyze_expiry_risk(inventory, forecasts=forecasts, horizon_days=horizon)
    if df.empty:
        st.info("No batch records available.")
        return

    soon = df[df["Days to Expiry"] <= horizon]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Batches Expiring ≤{horizon}d", len(soon))
    c2.metric("Units in Expiring Window", int(soon["Stock"].sum()))
    c3.metric("Potential Excess Units", int(df["Potential Excess Units"].sum()))
    c4.metric("Total Value at Risk", f"₹{int(df['Value at Risk (₹)'].sum()):,}")

    at_risk_chart = df[df["Value at Risk (₹)"] > 0].head(10)
    if not at_risk_chart.empty:
        with st.container(border=True):
            st.markdown("#### Top Batches by Wastage Value at Risk (₹)")
            tier_scale = alt.Scale(
                range=[PALETTE["critical"], PALETTE["warning"], PALETTE["steel_blue"], PALETTE["healthy"]]
            )
            chart = (
                alt.Chart(at_risk_chart)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                .encode(
                    y=alt.Y("Batch:N", sort="-x", title="Batch"),
                    x=alt.X("Value at Risk (₹):Q", title="Wastage Value at Risk (₹)"),
                    color=alt.Color("Expiry Risk Tier:N", scale=tier_scale, title="Risk Tier"),
                    tooltip=["Medicine", "Facility", "Batch", "Days to Expiry", "Potential Excess Units", "Value at Risk (₹)"],
                )
                .properties(height=250, description="Batches are ordered by value at risk; bar color identifies the expiry risk tier.")
            )
            st.altair_chart(chart, width="stretch")

    with st.container(border=True):
        st.dataframe(
            df[
                [
                    "Medicine",
                    "Facility",
                    "Batch",
                    "FEFO Rank",
                    "Stock",
                    "Expiry Date",
                    "Days to Expiry",
                    "Expected Consumption",
                    "Potential Excess Units",
                    "Value at Risk (₹)",
                    "Expiry Risk Tier",
                    "Expiry Recommendation",
                ]
            ],
            width="stretch",
            hide_index=True,
        )


def render_redistribution(
    inventory: pd.DataFrame,
    forecasts: pd.DataFrame,
    default_transit: int,
    default_shelf: int,
) -> None:
    """Render Smart Resource Redistribution constrained by expiry, cold-chain, and transit limits."""
    _section_header(
        "Redistribution Centre",
        "Match surplus donor batches to shortage clinics while respecting expiry, cold-chain, and road transit limits.",
    )
    c1, c2 = st.columns(2)
    with c1:
        max_transit = st.slider(
            "Maximum allowed transit time (hours)",
            min_value=4,
            max_value=36,
            value=int(default_transit),
            step=1,
        )
    with c2:
        min_shelf = st.slider(
            "Minimum usable shelf life on arrival (days)",
            min_value=3,
            max_value=30,
            value=int(default_shelf),
            step=1,
        )

    plan = generate_redistribution_plan(
        inventory,
        forecasts=forecasts,
        max_transit_hours=float(max_transit),
        min_usable_shelf_life_days=int(min_shelf),
    )

    if plan.empty:
        st.success("No feasible redistribution transfers needed under the selected transit and shelf-life constraints.")
        return

    approved: set[str] = st.session_state.setdefault("approved_transfers", set())
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Transfer Proposals", len(plan))
    k2.metric("Total Units Movable", int(plan["Suggested Units"].sum()))
    k3.metric("Expiry Wastage Prevented", f"₹{int(plan['Wastage Saved (₹)'].sum()):,}")
    k4.metric("Approved (Simulated)", f"{len(approved)} / {len(plan)}")

    with st.container(border=True):
        display = plan.copy()
        display["Approval Status"] = display["Proposal ID"].apply(
            lambda pid: "✅ Approved (Simulated)" if pid in approved else "⏳ Pending Review"
        )
        st.dataframe(display, width="stretch", hide_index=True)

        st.markdown("#### Authorize Simulated Transfer")
        col_a, col_b, col_c = st.columns([2.2, 1, 1])
        with col_a:
            selected_idx = st.selectbox(
                "Select transfer proposal",
                range(len(plan)),
                format_func=lambda i: (
                    f"{plan.iloc[i]['Proposal ID']} — {plan.iloc[i]['Medicine']} "
                    f"({int(plan.iloc[i]['Suggested Units'])}u: {plan.iloc[i]['Transfer From']} → {plan.iloc[i]['Transfer To']})"
                ),
            )
        chosen_id = str(plan.iloc[selected_idx]["Proposal ID"])
        with col_b:
            st.write("")
            if st.button("Approve Transfer", key="approve_trf_btn", width="stretch"):
                approved.add(chosen_id)
                st.success(f"Simulated authorization recorded for {chosen_id}. No physical stock moved.")
        with col_c:
            st.write("")
            if st.button("Clear Approvals", key="clear_trf_btn", width="stretch"):
                approved.clear()
                st.info("Simulated approvals cleared.")

    st.caption(
        "Transfer proposals require authorized clinical sign-off, batch physical verification, and cold-chain validation."
    )


def render_procurement(
    inventory: pd.DataFrame,
    forecasts: pd.DataFrame,
    redistribution_df: pd.DataFrame,
) -> None:
    """Render Intelligent Procurement Planning with transfer offsets and PO export."""
    _section_header(
        "Procurement Planning",
        "Calculate safety stock, reorder points, and purchase orders using trend-adjusted demand and lead times.",
    )
    c1, c2 = st.columns([1.2, 1])
    with c1:
        coverage_days = st.slider("Target post-replenishment coverage (days)", 14, 60, 30, 1)
    with c2:
        apply_transfers = st.checkbox(
            "Account for planned inter-facility transfers before ordering",
            value=True,
        )

    plan = compute_procurement_plan(
        inventory,
        forecasts=forecasts,
        redistribution_plan=redistribution_df,
        coverage_days=coverage_days,
        apply_transfer_offsets=apply_transfers,
    )
    if plan.empty:
        st.info("No procurement data available.")
        return

    imm_cnt = int((plan["Urgency"] == "Immediate Order").sum())
    total_units = int(plan["Suggested Order Qty"].sum())
    total_cost = int(plan["Estimated Order Cost (₹)"].sum())

    m1, m2, m3 = st.columns(3)
    m1.metric("Immediate Order Lines", imm_cnt)
    m2.metric("Total Suggested Order Units", f"{total_units:,}")
    m3.metric("Estimated Purchase Value", f"₹{total_cost:,}")

    with st.container(border=True):
        display = plan.copy()
        display["Urgency"] = display["Urgency"].map(format_status_label)
        st.dataframe(display, width="stretch", hide_index=True)

        po_export = sanitize_dataframe_for_csv(plan[plan["Suggested Order Qty"] > 0]).to_csv(index=False).encode("utf-8")
        st.download_button("↓ Export Purchase Order CSV", po_export, "curaflow_purchase_order.csv", "text/csv")


def render_ai_insights(
    forecasts: pd.DataFrame,
    expiry_df: pd.DataFrame,
    redistribution_df: pd.DataFrame,
    procurement_df: pd.DataFrame,
    use_gemini: bool = True,
) -> None:
    """Render Explainable AI Decision Intelligence cards and Supply Copilot."""
    _section_header(
        "AI Insights",
        "Explainable root-cause briefings detailing why risks occur, which facilities are impacted, and exact actions.",
    )

    insights = generate_decision_insights(forecasts, expiry_df, redistribution_df, procurement_df)
    for item in insights:
        render_insight_card(
            severity=item["Severity"],
            title=item["Title"],
            why=item["Why"],
            affected=item["Affected"],
            action=item["Action"],
        )

    with st.container(border=True):
        st.markdown("#### CuraFlow Supply Copilot")
        st.caption(
            "Ask about shortages, expiry wastage, redistribution plans, or a specific medicine/facility. "
            "Powered by CuraFlow's deterministic rule engine (plus optional GEMINI_API_KEY synthesis)."
        )

        q_col1, q_col2, q_col3 = st.columns(3)
        preset = ""
        if q_col1.button("Summarize transfer priorities", width="stretch"):
            preset = "Which redistribution transfers should we prioritize first?"
        if q_col2.button("Check expiry wastage risk", width="stretch"):
            preset = "Which batches are at risk of expiring soon?"
        if q_col3.button("Review immediate procurement", width="stretch"):
            preset = "Which medicines require immediate procurement orders?"

        query = st.text_input(
            "Ask a supply-chain question",
            value=preset,
            placeholder="e.g. Why is Insulin Glargine at risk, or what is happening at Riverside Clinic?",
        )
        if query:
            answer, engine = answer_supply_query(
                query,
                forecasts,
                expiry_df,
                redistribution_df,
                procurement_df,
                use_gemini=use_gemini,
            )
            st.info(f"**{engine}:**\n\n{answer}")


def render_simulator(inventory: pd.DataFrame, forecasts: pd.DataFrame) -> None:
    """Render interactive What-if Resilience & Supply Shock Simulator."""
    _section_header(
        "What-if Simulator",
        "Stress-test the facility network against demand surges, supplier delays, and transport disruptions.",
    )
    s1, s2, s3 = st.columns(3)
    with s1:
        demand_pct = st.slider("Demand change (%)", -30, 150, 25, 5)
    with s2:
        delay_days = st.slider("Additional supplier delay (days)", 0, 30, 5, 1)
    with s3:
        max_transit = st.slider("Max emergency transit (hours)", 4, 36, 12, 1)

    sim_df, summary = run_what_if_simulation(
        inventory,
        forecasts=forecasts,
        demand_change_pct=demand_pct,
        supplier_delay_days=delay_days,
        max_transit_hours=float(max_transit),
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Baseline Lead-Time Breaches", summary["baseline_breaches"])
    k2.metric(
        "Stressed Breaches",
        summary["stressed_breaches"],
        delta=f"{summary['new_breaches']:+d} vs baseline",
        delta_color="inverse",
    )
    k3.metric("Redistributable Buffer Units", f"{summary['transfer_units']:,}")
    k4.metric("Scenario Demand Multiplier", f"{1.0 + demand_pct / 100.0:.2f}×")

    if not sim_df.empty:
        with st.container(border=True):
            st.dataframe(
                sim_df[
                    [
                        "Medicine",
                        "Facility",
                        "Total Stock",
                        "Forecast Demand",
                        "Stressed Demand",
                        "Stressed Coverage (days)",
                        "Adjusted Lead Time (days)",
                        "Scenario Risk",
                    ]
                ],
                width="stretch",
                hide_index=True,
            )


def render_settings(settings: Dict[str, object]) -> None:
    """Render CuraFlow Settings page for workspace scope, alert thresholds, and data management."""
    _section_header(
        "Settings",
        "Configure facility network scope, predictive alert thresholds, AI Copilot mode, and session data.",
    )

    with st.container(border=True):
        st.markdown("#### Network & Alert Thresholds")
        c1, c2 = st.columns(2)
        facility_choices = ["All Network Facilities"] + sorted(FACILITIES.keys())
        cur_fac = str(settings.get("active_facility", "All Network Facilities"))
        fac_idx = facility_choices.index(cur_fac) if cur_fac in facility_choices else 0

        with c1:
            active_fac = st.selectbox("Default Header Facility Scope", facility_choices, index=fac_idx)
            high_days = st.slider("High-Risk Stockout Threshold (days)", 3, 14, int(settings.get("high_risk_days", 7)))
            med_days = st.slider(
                "Medium-Risk Stockout Threshold (days)",
                max(high_days + 1, 7),
                30,
                max(high_days + 1, int(settings.get("medium_risk_days", 14))),
            )
        with c2:
            exp_days = st.slider("Default Expiry Warning Window (days)", 14, 90, int(settings.get("expiry_days", 30)))
            max_tr = st.slider("Default Max Transit Time (hours)", 4, 36, int(settings.get("max_transit_hours", 12)))
            min_sl = st.slider(
                "Min Usable Shelf Life on Arrival (days)", 3, 30, int(settings.get("min_shelf_life_days", 7))
            )

        use_gemini = st.checkbox(
            "Enable optional Gemini API synthesis in Supply Copilot (when GEMINI_API_KEY env var is set)",
            value=bool(settings.get("use_gemini", True)),
        )

        if st.button("Save Settings", key="save_settings_btn"):
            settings.update(
                {
                    "active_facility": active_fac,
                    "high_risk_days": high_days,
                    "medium_risk_days": med_days,
                    "expiry_days": exp_days,
                    "max_transit_hours": max_tr,
                    "min_shelf_life_days": min_sl,
                    "use_gemini": use_gemini,
                }
            )
            st.success("CuraFlow settings saved and applied across all workspaces.")

    with st.container(border=True):
        st.markdown("#### Session Data & Reset Controls")
        d1, d2, d3 = st.columns(3)
        with d1:
            if st.button("Reset Added Batches", width="stretch"):
                st.session_state["added_batches"] = []
                st.success("Custom added stock batches cleared.")
        with d2:
            if st.button("Clear Transfer Approvals", width="stretch"):
                st.session_state["approved_transfers"] = set()
                st.success("Simulated transfer approvals cleared.")
        with d3:
            sample_csv = (
                "Medicine,Category,Facility,Batch,Stock,Minimum Stock,Daily Demand,Lead Time (days),Expiry Date,Unit Cost (₹),Cold Chain\n"
                "Paracetamol 500 mg,Analgesic,City General Hospital,B-DEMO-01,120,45,6.5,10,2027-04-15,6,False\n"
            ).encode("utf-8")
            st.download_button("↓ Download Sample CSV", sample_csv, "curaflow_sample_template.csv", "text/csv", width="stretch")
