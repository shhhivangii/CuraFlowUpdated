"""Additive supply-intelligence helpers: anomaly detection, therapeutic fallbacks, and shift handover briefs."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Set

import numpy as np
import pandas as pd

from medisync.config import FACILITIES


def detect_consumption_anomalies(
    history: pd.DataFrame,
    forecasts: pd.DataFrame | None = None,
    z_threshold: float = 1.5,
) -> pd.DataFrame:
    """Detect recent 7-day demand spikes against each facility-medicine historical baseline.

    Uses the prior 83 days (excluding the latest 7 days) as baseline mean and std dev,
    computing a Z-score for the most recent 7-day average consumption.
    """
    columns = [
        "Medicine",
        "Facility",
        "Baseline Mean/day",
        "Recent 7d Avg/day",
        "Spike (%)",
        "Z-Score",
        "Alert Level",
        "Current Stock",
        "Predicted Stockout (days)",
    ]
    if history is None or history.empty:
        return pd.DataFrame(columns=columns)

    fc_lookup: Dict[tuple[str, str], tuple[int, float]] = {}
    if forecasts is not None and not forecasts.empty:
        for _, r in forecasts.iterrows():
            fc_lookup[(str(r["Medicine"]), str(r["Facility"]))] = (
                int(r["Total Stock"]),
                float(r["Predicted Stockout (days)"]),
            )

    rows: List[Dict[str, object]] = []
    sorted_hist = history.sort_values("Date")
    for (med, fac), sub in sorted_hist.groupby(["Medicine", "Facility"]):
        vals = sub["Units Consumed"].to_numpy(dtype=float)
        if len(vals) < 21:
            continue
        baseline = vals[:-7]
        recent = vals[-7:]
        base_mean = float(np.mean(baseline))
        base_std = float(np.std(baseline, ddof=0))
        recent_mean = float(np.mean(recent))

        if base_std <= 0.05:
            continue
        # Standard error scaled for 7-day mean comparison
        z_score = round((recent_mean - base_mean) / (base_std / np.sqrt(7.0)), 2)
        if z_score < z_threshold or recent_mean <= base_mean:
            continue

        spike_pct = round(((recent_mean - base_mean) / max(0.1, base_mean)) * 100.0, 1)
        alert_level = "Acute Surge" if z_score >= 2.2 else "Elevated Demand"
        stock_qty, stockout_days = fc_lookup.get((str(med), str(fac)), (0, 0.0))

        rows.append(
            {
                "Medicine": str(med),
                "Facility": str(fac),
                "Baseline Mean/day": round(base_mean, 2),
                "Recent 7d Avg/day": round(recent_mean, 2),
                "Spike (%)": spike_pct,
                "Z-Score": z_score,
                "Alert Level": alert_level,
                "Current Stock": stock_qty,
                "Predicted Stockout (days)": stockout_days,
            }
        )

    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows).sort_values("Z-Score", ascending=False).reset_index(drop=True)


def find_therapeutic_alternatives(
    inventory: pd.DataFrame,
    forecasts: pd.DataFrame,
) -> pd.DataFrame:
    """Identify same-category stocked alternatives at the same facility for high-risk items.

    Intended strictly as pharmacist-reviewed therapeutic class availability cues,
    not automated clinical substitution.
    """
    columns = [
        "At-Risk Medicine",
        "Category",
        "Facility",
        "Days Cover Left",
        "Same-Class Available Medicine",
        "Alternative Stock (units)",
        "Alternative Cover (days)",
        "Governance Note",
    ]
    if inventory.empty or forecasts.empty:
        return pd.DataFrame(columns=columns)

    high_risk = forecasts[forecasts["Risk Level"] == "High"]
    if high_risk.empty:
        return pd.DataFrame(columns=columns)

    fac_med_fc = forecasts.set_index(["Medicine", "Facility"])
    results: List[Dict[str, object]] = []

    for _, risk_row in high_risk.iterrows():
        med = str(risk_row["Medicine"])
        cat = str(risk_row["Category"])
        fac = str(risk_row["Facility"])

        candidates = forecasts[
            (forecasts["Facility"] == fac)
            & (forecasts["Category"] == cat)
            & (forecasts["Medicine"] != med)
            & (forecasts["Predicted Stockout (days)"] >= 10.0)
            & (forecasts["Total Stock"] > forecasts["Minimum Stock"])
        ].sort_values("Predicted Stockout (days)", ascending=False)

        for _, alt_row in candidates.head(2).iterrows():
            alt_med = str(alt_row["Medicine"])
            alt_stock = int(alt_row["Total Stock"])
            alt_cover = float(alt_row["Predicted Stockout (days)"])
            results.append(
                {
                    "At-Risk Medicine": med,
                    "Category": cat,
                    "Facility": fac,
                    "Days Cover Left": float(risk_row["Predicted Stockout (days)"]),
                    "Same-Class Available Medicine": alt_med,
                    "Alternative Stock (units)": alt_stock,
                    "Alternative Cover (days)": alt_cover,
                    "Governance Note": "Requires licensed pharmacist / prescriber clinical approval.",
                }
            )

    if not results:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(results).drop_duplicates().reset_index(drop=True)


def build_transfer_route_points(redistribution_df: pd.DataFrame) -> pd.DataFrame:
    """Enrich redistribution proposals with donor and receiver coordinates for arc mapping."""
    if redistribution_df is None or redistribution_df.empty:
        return pd.DataFrame()

    rows = []
    for _, r in redistribution_df.iterrows():
        src = FACILITIES.get(str(r["Transfer From"]))
        dst = FACILITIES.get(str(r["Transfer To"]))
        if src is None or dst is None:
            continue
        rows.append(
            {
                "Proposal ID": r["Proposal ID"],
                "Medicine": r["Medicine"],
                "Batch": r["Batch"],
                "Transfer From": r["Transfer From"],
                "Transfer To": r["Transfer To"],
                "Suggested Units": int(r["Suggested Units"]),
                "Transit (hrs)": float(r["Transit (hrs)"]),
                "Wastage Saved (₹)": int(r["Wastage Saved (₹)"]),
                "src_lat": src.latitude,
                "src_lon": src.longitude,
                "dst_lat": dst.latitude,
                "dst_lon": dst.longitude,
            }
        )
    return pd.DataFrame(rows)


def build_shift_handover_brief(
    inventory: pd.DataFrame,
    forecasts: pd.DataFrame,
    expiry_df: pd.DataFrame,
    redistribution_df: pd.DataFrame,
    procurement_df: pd.DataFrame,
    approved_ids: Set[str] | None = None,
) -> str:
    """Generate a structured Markdown shift handover brief for the Chief Pharmacist."""
    approved = approved_ids or set()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    high_risk = forecasts[forecasts["Risk Level"] == "High"] if not forecasts.empty else pd.DataFrame()
    exp_soon = expiry_df[expiry_df["Days to Expiry"] <= 30] if not expiry_df.empty else pd.DataFrame()
    imm_po = procurement_df[procurement_df["Urgency"] == "Immediate Order"] if not procurement_df.empty else pd.DataFrame()

    lines = [
        "# CuraFlow — Pharmacy Shift Handover Brief",
        f"**Generated:** {now_str}",
        "**Scope:** Simulated Multi-Facility Supply Network (Decision Support Only)",
        "",
        "## 1. Network Snapshot",
        f"- **Facilities Monitored:** {int(inventory['Facility'].nunique()) if not inventory.empty else 0}",
        f"- **Distinct Medicines Tracked:** {int(inventory['Medicine'].nunique()) if not inventory.empty else 0}",
        f"- **High-Risk Stockout Alerts:** {len(high_risk)}",
        f"- **Batches Expiring ≤30 Days:** {len(exp_soon)}",
        f"- **Redistribution Proposals:** {len(redistribution_df)} ({len(approved)} simulated approval(s))",
        f"- **Immediate Procurement Lines:** {len(imm_po)}",
        "",
        "## 2. Priority Stockout Risks",
    ]

    if high_risk.empty:
        lines.append("- None detected.")
    else:
        for _, r in high_risk.head(8).iterrows():
            lines.append(
                f"- **{r['Medicine']}** @ {r['Facility']}: {int(r['Total Stock'])} units "
                f"(~{r['Predicted Stockout (days)']}d cover, lead time {int(r['Lead Time (days)'])}d)"
            )

    lines.extend(["", "## 3. Expiry / FEFO Actions (≤30 Days)"])
    if exp_soon.empty:
        lines.append("- No batches within the 30-day expiry window.")
    else:
        for _, r in exp_soon.head(6).iterrows():
            lines.append(
                f"- **{r['Medicine']}** (`{r['Batch']}`) @ {r['Facility']}: "
                f"expires in {int(r['Days to Expiry'])}d — {r['Expiry Recommendation']}"
            )

    lines.extend(["", "## 4. Redistribution Plan"])
    if redistribution_df.empty:
        lines.append("- No inter-facility transfers currently required.")
    else:
        for _, r in redistribution_df.head(8).iterrows():
            status = "APPROVED (Simulated)" if str(r["Proposal ID"]) in approved else "PENDING"
            lines.append(
                f"- **{r['Proposal ID']}** [{status}]: {int(r['Suggested Units'])} units of {r['Medicine']} "
                f"({r['Transfer From']} → {r['Transfer To']}, {r['Transit (hrs)']}h transit, "
                f"₹{int(r['Wastage Saved (₹)']):,} wastage saved)"
            )

    lines.extend(["", "## 5. Immediate Purchase Orders"])
    if imm_po.empty:
        lines.append("- No immediate purchase orders required.")
    else:
        for _, r in imm_po.iterrows():
            lines.append(
                f"- **{r['Medicine']}**: order **{int(r['Suggested Order Qty']):,} units** "
                f"(est. ₹{int(r['Estimated Order Cost (₹)']):,})"
            )

    lines.extend(
        [
            "",
            "---",
            "*Note: All figures are simulated decision-support estimates. Physical transfers and clinical substitutions require authorized pharmacist sign-off.*",
        ]
    )
    return "\n".join(lines)
