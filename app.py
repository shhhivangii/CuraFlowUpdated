"""CuraFlow — Streamlit entrypoint for Last-Mile Pharmacy Supply Intelligence."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from medisync.config import (
    EXPIRY_WARNING_DAYS,
    HIGH_RISK_DAYS,
    MEDIUM_RISK_DAYS,
    MIN_USABLE_SHELF_LIFE_DAYS,
)
from medisync.data_generator import enrich_inventory_metrics, generate_network_data
from medisync.expiry import analyze_expiry_risk
from medisync.forecasting import compute_stockout_forecasts
from medisync.procurement import compute_procurement_plan
from medisync.redistribution import generate_redistribution_plan
from ui.styles import inject_styles, render_header
from ui.views import (
    render_ai_insights,
    render_challenge_alignment,
    render_expiry,
    render_forecasting,
    render_inventory,
    render_overview,
    render_procurement,
    render_redistribution,
    render_settings,
    render_simulator,
)

st.set_page_config(
    page_title="CuraFlow | Pharmacy Supply Intelligence",
    page_icon="✚",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_styles()


@st.cache_data(show_spinner=False)
def load_simulated_network(seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load cached reproducible synthetic network dataset."""
    return generate_network_data(seed=seed)


@st.cache_data(show_spinner=False)
def compute_analytics_bundle(
    inventory: pd.DataFrame,
    history: pd.DataFrame,
    high_risk_days: float,
    medium_risk_days: float,
    expiry_days: int,
    max_transit_hours: float,
    min_shelf_life_days: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compute core supply-intelligence tables with caching for responsive interaction."""
    forecasts = compute_stockout_forecasts(
        inventory,
        history=history,
        high_risk_days=high_risk_days,
        medium_risk_days=medium_risk_days,
    )
    expiry_df = analyze_expiry_risk(inventory, forecasts=forecasts, horizon_days=expiry_days)
    redistribution_df = generate_redistribution_plan(
        inventory,
        forecasts=forecasts,
        max_transit_hours=max_transit_hours,
        min_usable_shelf_life_days=min_shelf_life_days,
    )
    procurement_df = compute_procurement_plan(inventory, forecasts=forecasts, redistribution_plan=redistribution_df)
    return forecasts, expiry_df, redistribution_df, procurement_df


settings = st.session_state.setdefault(
    "settings",
    {
        "active_facility": "All Network Facilities",
        "high_risk_days": int(HIGH_RISK_DAYS),
        "medium_risk_days": int(MEDIUM_RISK_DAYS),
        "expiry_days": int(EXPIRY_WARNING_DAYS),
        "max_transit_hours": 12,
        "min_shelf_life_days": int(MIN_USABLE_SHELF_LIFE_DAYS),
        "use_gemini": True,
    },
)

sim_inventory, sim_history, facilities_df = load_simulated_network(seed=42)

if "custom_inventory" in st.session_state:
    base_inventory = st.session_state["custom_inventory"]
    active_history = pd.DataFrame(columns=["Date", "Medicine", "Facility", "Units Consumed"])
    source_label = "CUSTOM CSV"
else:
    base_inventory = sim_inventory
    active_history = sim_history
    source_label = "SIMULATED DATA"

added_batches = st.session_state.get("added_batches", [])
if added_batches:
    added_df = pd.DataFrame(added_batches)
    combined = pd.concat([base_inventory.drop(columns=["Days of Stock", "Stock Status", "Days to Expiry", "Expiry Status"], errors="ignore"), added_df], ignore_index=True)
    active_inventory = enrich_inventory_metrics(combined)
else:
    active_inventory = enrich_inventory_metrics(base_inventory)

forecasts_df, expiry_df, redistribution_df, procurement_df = compute_analytics_bundle(
    active_inventory,
    active_history,
    float(settings["high_risk_days"]),
    float(settings["medium_risk_days"]),
    int(settings["expiry_days"]),
    float(settings["max_transit_hours"]),
    int(settings["min_shelf_life_days"]),
)

NAV_ITEMS = [
    ("Overview", "📊  Overview"),
    ("Medicine Inventory", "💊  Medicine Inventory"),
    ("Stockout Forecasting", "📈  Stockout Forecasting"),
    ("Expiry Intelligence", "⏳  Expiry Intelligence"),
    ("Redistribution Centre", "🔄  Redistribution Centre"),
    ("Procurement Planning", "🛒  Procurement Planning"),
    ("AI Insights", "✨  AI Insights"),
    ("What-if Simulator", "🎛️  What-if Simulator"),
    ("Settings", "⚙️  Settings"),
    ("Challenge Alignment", "Challenge Alignment"),
]
PAGE_KEYS = [k for k, _ in NAV_ITEMS]
LABEL_BY_KEY = dict(NAV_ITEMS)
KEY_BY_LABEL = {v: k for k, v in NAV_ITEMS}

current_page = st.session_state.get("active_page", "Overview")
if current_page not in PAGE_KEYS:
    current_page = "Overview"

with st.sidebar:
    st.markdown(
        """
        <div class="sidebar-brand">
          <div class="sidebar-logo">✚</div>
          <div>
            <div class="sidebar-title">CuraFlow</div>
            <div class="sidebar-sub">Pharmacy Intelligence</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    selected_label = st.radio(
        "Application navigation",
        [lbl for _, lbl in NAV_ITEMS],
        index=PAGE_KEYS.index(current_page),
    )
    selected_page = KEY_BY_LABEL[selected_label]
    st.session_state["active_page"] = selected_page

    st.markdown("---")
    st.caption(f"Mode: {source_label}")
    st.caption("No patient / PII records")
    st.caption("Decision support simulation")

render_header(selected_page, str(settings["active_facility"]), source_label)

if selected_page == "Overview":
    render_overview(active_inventory, facilities_df, forecasts_df, expiry_df, redistribution_df)
elif selected_page == "Medicine Inventory":
    render_inventory(active_inventory)
elif selected_page == "Stockout Forecasting":
    render_forecasting(forecasts_df, active_history)
elif selected_page == "Expiry Intelligence":
    render_expiry(active_inventory, forecasts_df, int(settings["expiry_days"]))
elif selected_page == "Redistribution Centre":
    render_redistribution(
        active_inventory,
        forecasts_df,
        int(settings["max_transit_hours"]),
        int(settings["min_shelf_life_days"]),
    )
elif selected_page == "Procurement Planning":
    render_procurement(active_inventory, forecasts_df, redistribution_df)
elif selected_page == "AI Insights":
    render_ai_insights(
        forecasts_df,
        expiry_df,
        redistribution_df,
        procurement_df,
        use_gemini=bool(settings.get("use_gemini", True)),
    )
elif selected_page == "What-if Simulator":
    render_simulator(active_inventory, forecasts_df)
elif selected_page == "Settings":
    render_settings(settings)
elif selected_page == "Challenge Alignment":
    render_challenge_alignment()
