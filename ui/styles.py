"""CuraFlow SaaS styling, enterprise header, coloured pill badges, and card helpers."""

from __future__ import annotations

import streamlit as st

from medisync.security import escape_html

APP_CSS = """
<style>
:root {
    --deep-navy: #101E35;
    --dark-blue: #19365B;
    --steel-blue: #315C85;
    --pale-blue: #DCE8F5;
    --page-bg: #F5F7FA;
    --card-bg: #FFFFFF;
    --text-primary: #202B3C;
    --text-muted: #5F6B7A;
    --critical: #C94B50;
    --success: #39866B;
    --amber: #B45309;
    --border: #E2E8F0;
}

html, body, [class*="css"] {
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    color: var(--text-primary);
}

.stApp {
    background-color: var(--page-bg);
}

/* Hide noisy default Streamlit toolbar clutter while keeping sidebar toggle accessible */
header[data-testid="stHeader"] {
    background: transparent;
    height: 2.2rem;
}
#MainMenu, footer, .stDeployButton, div[data-testid="stAppDeployButton"] {
    display: none !important;
}

section[data-testid="stMain"] {
    flex: 1 1 auto !important;
    min-width: 0 !important;
    width: 100% !important;
}

.block-container, div[data-testid="stMainBlockContainer"] {
    padding-top: 1rem !important;
    padding-bottom: 2.5rem !important;
    padding-left: 1.75rem !important;
    padding-right: 1.75rem !important;
    max-width: 100% !important;
    width: 100% !important;
}

/* Dark-navy SaaS sidebar rail — collapses cleanly to 0 when minimized */
section[data-testid="stSidebar"] {
    background-color: var(--deep-navy);
    border-right: 1px solid #1C2F4E;
    transition: width 0.2s ease, min-width 0.2s ease;
}
section[data-testid="stSidebar"][aria-expanded="true"] {
    min-width: 248px !important;
    max-width: 268px !important;
    width: 256px !important;
}
section[data-testid="stSidebar"][aria-expanded="false"] {
    min-width: 0 !important;
    max-width: 0 !important;
    width: 0 !important;
    border-right: none !important;
    overflow: hidden !important;
}
section[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.1rem;
}
section[data-testid="stSidebar"] * {
    color: #F5F7FA !important;
}
section[data-testid="stSidebar"] .sidebar-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 4px 8px 14px 8px;
    border-bottom: 1px solid rgba(220, 232, 245, 0.14);
    margin-bottom: 12px;
}
section[data-testid="stSidebar"] .sidebar-logo {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    background: var(--steel-blue);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 17px;
    color: #FFFFFF !important;
}
section[data-testid="stSidebar"] .sidebar-title {
    font-size: 18px;
    font-weight: 800;
    letter-spacing: -0.3px;
    line-height: 1.1;
}
section[data-testid="stSidebar"] .sidebar-sub {
    font-size: 10.5px;
    letter-spacing: 0.7px;
    color: #A9BDD6 !important;
    text-transform: uppercase;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div {
    gap: 3px;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label {
    padding: 9px 12px;
    border-radius: 9px;
    font-size: 13.5px;
    font-weight: 500;
    transition: background-color 0.15s ease;
    border-left: 3px solid transparent;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label:hover {
    background-color: var(--dark-blue);
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-checked="true"],
section[data-testid="stSidebar"] div[data-testid="stRadio"] label:has(input:checked) {
    background-color: var(--dark-blue);
    border-left: 3px solid var(--pale-blue);
    font-weight: 700;
}
/* Hide circular radio dots for clean SaaS icon menu feel */
/* Focus visibility for accessibility */
*:focus-visible {
    outline: 2px solid var(--steel-blue) !important;
    outline-offset: 2px !important;
}

/* Top horizontal SaaS header card */
.cf-topbar {
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 13px 20px;
    margin-bottom: 18px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    box-shadow: 0 1px 3px rgba(16, 30, 53, 0.05);
}
.cf-topbar-left {
    display: flex;
    align-items: center;
    gap: 14px;
    flex-wrap: wrap;
}
.cf-brand-badge {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: linear-gradient(135deg, var(--deep-navy), var(--steel-blue));
    color: #FFFFFF;
    font-weight: 800;
    font-size: 18px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}
.cf-brand-name {
    font-size: 20px;
    font-weight: 800;
    color: var(--deep-navy);
    letter-spacing: -0.4px;
    line-height: 1.15;
}
.cf-brand-name span {
    color: var(--steel-blue);
}
.cf-breadcrumb {
    font-size: 12.5px;
    color: var(--text-muted);
    margin-top: 2px;
}
.cf-topbar-right {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
}
.cf-facility-chip {
    background: var(--pale-blue);
    color: var(--dark-blue);
    border: 1px solid #C3D7EE;
    border-radius: 8px;
    padding: 5px 11px;
    font-size: 12.5px;
    font-weight: 600;
}
.cf-live-pill {
    background: #E8F5F0;
    color: var(--success);
    border: 1px solid #B7E0D1;
    border-radius: 999px;
    padding: 4px 11px;
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.4px;
}
.cf-avatar-wrap {
    display: flex;
    align-items: center;
    gap: 8px;
    padding-left: 8px;
    border-left: 1px solid var(--border);
}
.cf-avatar {
    width: 34px;
    height: 34px;
    border-radius: 999px;
    background: var(--dark-blue);
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}
.cf-avatar-meta {
    line-height: 1.15;
}
.cf-avatar-name {
    font-size: 12.5px;
    font-weight: 700;
    color: var(--text-primary);
}
.cf-avatar-role {
    font-size: 11px;
    color: var(--text-muted);
}

/* KPI Metrics & White Cards */
div[data-testid="stMetric"] {
    background: var(--card-bg);
    border: 1px solid var(--border);
    padding: 16px 18px;
    border-radius: 12px;
    box-shadow: 0 1px 2px rgba(16, 30, 53, 0.04);
}
div[data-testid="stMetricLabel"] {
    color: var(--text-muted);
    font-size: 12.5px;
    font-weight: 600;
}
div[data-testid="stMetricValue"] {
    color: var(--deep-navy);
    font-weight: 700;
}

.cf-card {
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px 20px;
    box-shadow: 0 1px 3px rgba(16, 30, 53, 0.04);
    margin-bottom: 16px;
}
.cf-card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 12px;
    gap: 10px;
    flex-wrap: wrap;
}
.cf-card-title {
    font-size: 16px;
    font-weight: 700;
    color: var(--deep-navy);
}
.cf-card-sub {
    font-size: 12.5px;
    color: var(--text-muted);
}

/* Enterprise Inventory HTML Table Card */
.cf-table-wrap {
    width: 100%;
    overflow-x: auto;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--card-bg);
}
.cf-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13.5px;
    text-align: left;
}
.cf-table thead th {
    background: #F8FAFC;
    color: var(--text-muted);
    font-size: 11.5px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.45px;
    padding: 12px 14px;
    border-bottom: 1px solid var(--border);
    white-space: nowrap;
}
.cf-table tbody td {
    padding: 13px 14px;
    border-bottom: 1px solid #EEF2F6;
    color: var(--text-primary);
    vertical-align: middle;
}
.cf-table tbody tr:last-child td {
    border-bottom: none;
}
.cf-table tbody tr:hover {
    background: #F8FBFF;
}
.cf-med-name {
    font-weight: 700;
    color: var(--deep-navy);
}
.cf-med-meta {
    font-size: 11.5px;
    color: var(--text-muted);
    margin-top: 2px;
}

/* Coloured Pill Badges (Red, Blue, Amber, Green) */
.cf-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 700;
    white-space: nowrap;
}
.cf-pill-red {
    background: #FDECEE;
    color: var(--critical);
    border: 1px solid #F5C2C5;
}
.cf-pill-blue {
    background: var(--pale-blue);
    color: var(--dark-blue);
    border: 1px solid #BDD3EC;
}
.cf-pill-amber {
    background: #FEF3C7;
    color: var(--amber);
    border: 1px solid #FDE68A;
}
.cf-pill-green {
    background: #E8F5F0;
    color: var(--success);
    border: 1px solid #B7E0D1;
}
.cf-action-chip {
    display: inline-block;
    padding: 4px 9px;
    border-radius: 7px;
    font-size: 11.5px;
    font-weight: 600;
    background: #F1F5F9;
    color: var(--dark-blue);
    border: 1px solid #CBD5E1;
    margin-right: 4px;
}

/* Primary & Secondary Buttons */
.stButton > button, .stDownloadButton > button {
    background-color: var(--dark-blue);
    color: #FFFFFF;
    border: 1px solid var(--dark-blue);
    border-radius: 9px;
    font-weight: 600;
    font-size: 13.5px;
    padding: 0.45rem 0.95rem;
    transition: all 0.15s ease;
}
.stButton > button:hover, .stDownloadButton > button:hover {
    background-color: var(--steel-blue);
    border-color: var(--steel-blue);
    color: #FFFFFF;
}

/* Decision Insight Cards */
.insight-card {
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-left: 5px solid var(--dark-blue);
    border-radius: 12px;
    padding: 15px 18px;
    margin-bottom: 12px;
    box-shadow: 0 1px 2px rgba(16, 30, 53, 0.04);
}
.insight-critical { border-left-color: var(--critical); }
.insight-warning { border-left-color: var(--amber); }
.insight-healthy { border-left-color: var(--success); }
.insight-title {
    font-size: 15px;
    font-weight: 700;
    color: var(--deep-navy);
    margin-bottom: 6px;
}
.insight-row {
    font-size: 13.5px;
    color: var(--text-primary);
    margin-bottom: 4px;
    line-height: 1.48;
}
</style>
"""


def inject_styles() -> None:
    """Inject CuraFlow enterprise SaaS CSS."""
    st.markdown(APP_CSS, unsafe_allow_html=True)


def render_header(
    active_page: str,
    facility_label: str,
    data_source_label: str,
) -> None:
    """Render horizontal SaaS header with CuraFlow logo, facility, breadcrumb, LIVE pill, and profile avatar."""
    safe_page = escape_html(active_page)
    safe_fac = escape_html(facility_label)
    safe_source = escape_html(data_source_label)
    st.markdown(
        f"""
        <div class="cf-topbar" role="banner">
          <div class="cf-topbar-left">
            <div class="cf-brand-badge" aria-hidden="true">✚</div>
            <div>
              <div class="cf-brand-name">Cura<span>Flow</span></div>
              <div class="cf-breadcrumb">Pharmacy Supply Intelligence &nbsp;›&nbsp; <strong>{safe_page}</strong></div>
            </div>
          </div>
          <div class="cf-topbar-right">
            <span class="cf-facility-chip" title="Active Network Scope">⛨ &nbsp;{safe_fac}</span>
            <span class="cf-live-pill" title="{safe_source}">● LIVE • {safe_source}</span>
            <div class="cf-avatar-wrap" aria-label="Role profile">
              <div class="cf-avatar" aria-hidden="true">CP</div>
              <div class="cf-avatar-meta">
                <div class="cf-avatar-name">Chief Pharmacist</div>
                <div class="cf-avatar-role">Pharmacy Operations</div>
              </div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_status_label(value: str) -> str:
    """Pair visual icon and explicit text so status never relies on color alone."""
    mapping = {
        "Critical": "🔴 Critical",
        "High": "🔴 High",
        "Low": "🔵 Low",
        "Medium": "🔵 Medium",
        "Healthy": "🟢 Healthy",
        "Immediate Order": "🔴 Immediate Order",
        "Order This Week": "🟠 Order This Week",
        "Scheduled": "🔵 Scheduled",
        "Adequate": "🟢 Adequate",
    }
    return mapping.get(value, value)


def stock_pill_html(status: str, total_stock: int) -> str:
    """Return coloured pill HTML badge for stock health (Red=Critical/Low, Blue=Normal/Low, Green=Healthy)."""
    safe_qty = escape_html(f"{total_stock:,} units")
    if status == "Critical":
        return f'<span class="cf-pill cf-pill-red">● Critical ({safe_qty})</span>'
    if status == "Low":
        return f'<span class="cf-pill cf-pill-blue">● Normal / Low ({safe_qty})</span>'
    return f'<span class="cf-pill cf-pill-green">● Healthy ({safe_qty})</span>'


def expiry_pill_html(nearest_expiry: object, days_to_expiry: int) -> str:
    """Return coloured pill HTML badge for expiry (Red=Expired, Amber=Approaching, Green=Valid)."""
    safe_date = escape_html(str(nearest_expiry))
    if days_to_expiry < 0:
        return f'<span class="cf-pill cf-pill-red">Expired ({safe_date})</span>'
    if days_to_expiry <= 30:
        return f'<span class="cf-pill cf-pill-amber">Expiring {days_to_expiry}d ({safe_date})</span>'
    return f'<span class="cf-pill cf-pill-green">{safe_date} ({days_to_expiry}d)</span>'


def render_insight_card(severity: str, title: str, why: str, affected: str, action: str) -> None:
    """Render an escaped, accessible decision-intelligence briefing card."""
    sev_class = {
        "Critical": "insight-critical",
        "Warning": "insight-warning",
        "Healthy": "insight-healthy",
    }.get(severity, "")
    badge = {
        "Critical": '<span class="cf-pill cf-pill-red">CRITICAL</span>',
        "Warning": '<span class="cf-pill cf-pill-amber">EXPIRY WARNING</span>',
        "Healthy": '<span class="cf-pill cf-pill-green">HEALTHY</span>',
    }.get(severity, escape_html(severity))
    st.markdown(
        f"""
        <div class="insight-card {sev_class}" role="article" aria-label="{escape_html(title)}">
          <div class="insight-title">{badge} &nbsp; {escape_html(title)}</div>
          <div class="insight-row"><strong>Why:</strong> {escape_html(why)}</div>
          <div class="insight-row"><strong>Affected:</strong> {escape_html(affected)}</div>
          <div class="insight-row"><strong>Recommended Action:</strong> {escape_html(action)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
