"""Explainable AI Decision Intelligence and optional Gemini Supply Copilot."""

from __future__ import annotations

import os
from typing import Dict, List

import pandas as pd
import requests


def generate_decision_insights(
    forecasts: pd.DataFrame,
    expiry_df: pd.DataFrame,
    redistribution_df: pd.DataFrame,
    procurement_df: pd.DataFrame,
) -> List[Dict[str, str]]:
    """Build structured, explainable decision briefings covering WHY, WHICH, and ACTION."""
    insights: List[Dict[str, str]] = []

    if not forecasts.empty:
        high_risk = forecasts[forecasts["Risk Level"] == "High"]
        for _, row in high_risk.head(6).iterrows():
            med = str(row["Medicine"])
            fac = str(row["Facility"])
            days_left = float(row["Predicted Stockout (days)"])
            lead = int(row["Lead Time (days)"])
            trend = float(row["Demand Trend (%)"])

            reasons = []
            if trend > 10:
                reasons.append(f"demand surged +{trend:.1f}% vs prior 30-day baseline")
            if row["Lead Time Breach"]:
                reasons.append(f"remaining cover ({days_left:.1f}d) is shorter than supplier lead time ({lead}d)")
            if int(row["Total Stock"]) < int(row["Minimum Stock"]):
                reasons.append(f"stock ({int(row['Total Stock'])} units) is below safety minimum ({int(row['Minimum Stock'])})")
            if not reasons:
                reasons.append(f"current burn rate ({row['Forecast Demand']}/day) depletes stock in {days_left:.1f} days")

            matching_trf = (
                redistribution_df[
                    (redistribution_df["Medicine"] == med) & (redistribution_df["Transfer To"] == fac)
                ]
                if not redistribution_df.empty
                else pd.DataFrame()
            )
            if not matching_trf.empty:
                top_trf = matching_trf.iloc[0]
                action = (
                    f"Approve {top_trf['Proposal ID']}: transfer {int(top_trf['Suggested Units'])} units "
                    f"from {top_trf['Transfer From']} ({top_trf['Transit (hrs)']}h transit) to avert stockout."
                )
            else:
                proc_row = (
                    procurement_df[procurement_df["Medicine"] == med]
                    if not procurement_df.empty
                    else pd.DataFrame()
                )
                if not proc_row.empty and int(proc_row.iloc[0]["Suggested Order Qty"]) > 0:
                    order_qty = int(proc_row.iloc[0]["Suggested Order Qty"])
                    action = f"Expedite emergency procurement of {order_qty} units (no valid surplus donor within transit limits)."
                else:
                    action = "Trigger emergency vendor replenishment and monitor daily consumption."

            insights.append(
                {
                    "Severity": "Critical",
                    "Title": f"Imminent Stockout: {med} at {fac}",
                    "Why": "; ".join(reasons).capitalize() + ".",
                    "Affected": f"{fac} ({int(row['Total Stock'])} units left, depletes ~{row['Predicted Stockout Date']}).",
                    "Action": action,
                }
            )

    if not expiry_df.empty:
        at_risk_exp = expiry_df[(expiry_df["Days to Expiry"] <= 30) & (expiry_df["Potential Excess Units"] > 0)]
        for _, row in at_risk_exp.head(4).iterrows():
            med = str(row["Medicine"])
            fac = str(row["Facility"])
            batch = str(row["Batch"])
            excess = int(row["Potential Excess Units"])
            val = int(row["Value at Risk (₹)"])
            d_exp = int(row["Days to Expiry"])
            insights.append(
                {
                    "Severity": "Warning",
                    "Title": f"Expiry Wastage Risk: {med} ({batch}) at {fac}",
                    "Why": (
                        f"Batch expires in {d_exp} days, but local demand ({row['Effective Demand']}/day) "
                        f"leaves ~{excess} excess units unconsumed."
                    ),
                    "Affected": f"{fac} — ₹{val:,} at risk across {excess} surplus units.",
                    "Action": "Enforce FEFO dispensing immediately and prioritize outbound redistribution to deficit clinics.",
                }
            )

    if not insights:
        insights.append(
            {
                "Severity": "Healthy",
                "Title": "Network Supply Balanced",
                "Why": "All tracked medicines exceed minimum buffers and no short-term expiry excess was detected.",
                "Affected": "All facilities operating within target coverage.",
                "Action": "Continue routine weekly demand monitoring and scheduled procurement.",
            }
        )

    return insights


def _local_copilot_answer(
    question: str,
    forecasts: pd.DataFrame,
    expiry_df: pd.DataFrame,
    redistribution_df: pd.DataFrame,
    procurement_df: pd.DataFrame,
) -> str:
    """Deterministic, zero-hallucination supply intelligence answer derived strictly from computed tables."""
    q = question.lower().strip()
    if not q:
        return "Ask about stockout risks, expiring batches, redistribution transfers, procurement orders, or a specific medicine/facility."

    # Check if user asked about a specific medicine
    if not forecasts.empty:
        for med in forecasts["Medicine"].unique():
            if med.lower().split()[0] in q or med.lower() in q:
                sub = forecasts[forecasts["Medicine"] == med]
                worst = sub.sort_values("Predicted Stockout (days)").iloc[0]
                trf = (
                    redistribution_df[redistribution_df["Medicine"] == med]
                    if not redistribution_df.empty
                    else pd.DataFrame()
                )
                trf_note = (
                    f"{len(trf)} transfer proposal(s) available (top: {int(trf.iloc[0]['Suggested Units'])} units "
                    f"from {trf.iloc[0]['Transfer From']} → {trf.iloc[0]['Transfer To']})."
                    if not trf.empty
                    else "No redistribution transfers currently proposed."
                )
                return (
                    f"**{med}** is tracked across {len(sub)} facilities (total {int(sub['Total Stock'].sum())} units). "
                    f"Highest urgency is at **{worst['Facility']}** with **{int(worst['Total Stock'])} units** "
                    f"(~{worst['Predicted Stockout (days)']} days left, risk: **{worst['Risk Level']}**). {trf_note}"
                )

        # Check if user asked about a specific facility
        for fac in forecasts["Facility"].unique():
            if fac.lower().split()[0] in q or fac.lower() in q:
                sub = forecasts[forecasts["Facility"] == fac]
                high = sub[sub["Risk Level"] == "High"]
                top_names = ", ".join(high["Medicine"].head(3).tolist()) or "none"
                return (
                    f"**{fac}** tracks {len(sub)} medicines ({int(sub['Total Stock'].sum())} total units). "
                    f"There are **{len(high)} high-risk item(s)**: {top_names}."
                )

    if any(k in q for k in ("expir", "waste", "fefo", "spoil")):
        if expiry_df.empty:
            return "No inventory records available for expiry analysis."
        soon = expiry_df[expiry_df["Days to Expiry"] <= 30]
        val = int(soon["Value at Risk (₹)"].sum())
        return (
            f"**{len(soon)} batch(es)** expire within 30 days, representing **{int(soon['Potential Excess Units'].sum())} "
            f"potential excess units** (₹{val:,} at risk). Top priority: "
            + (
                f"{soon.iloc[0]['Medicine']} ({soon.iloc[0]['Batch']}) at {soon.iloc[0]['Facility']} "
                f"in {int(soon.iloc[0]['Days to Expiry'])} days."
                if not soon.empty
                else "none."
            )
        )

    if any(k in q for k in ("transfer", "redistrib", "move", "surplus")):
        if redistribution_df.empty:
            return "No constrained inter-facility transfers are currently required or feasible within transit limits."
        total_u = int(redistribution_df["Suggested Units"].sum())
        saved = int(redistribution_df["Wastage Saved (₹)"].sum())
        top = redistribution_df.iloc[0]
        return (
            f"**{len(redistribution_df)} redistribution proposal(s)** identified totaling **{total_u} units** "
            f"(₹{saved:,} expiry wastage prevented). Highest priority: **{top['Proposal ID']}** — move "
            f"{int(top['Suggested Units'])} units of {top['Medicine']} from {top['Transfer From']} to "
            f"{top['Transfer To']} ({top['Transit (hrs)']}h transit)."
        )

    if any(k in q for k in ("buy", "order", "procure", "budget", "cost")):
        if procurement_df.empty:
            return "No procurement lines calculated."
        imm = procurement_df[procurement_df["Urgency"] == "Immediate Order"]
        total_cost = int(procurement_df["Estimated Order Cost (₹)"].sum())
        return (
            f"**{len(imm)} medicine(s)** require an **Immediate Order**. Total recommended network procurement "
            f"is **{int(procurement_df['Suggested Order Qty'].sum()):,} units** valued at **₹{total_cost:,}**."
        )

    high_cnt = int((forecasts["Risk Level"] == "High").sum()) if not forecasts.empty else 0
    trf_cnt = len(redistribution_df) if not redistribution_df.empty else 0
    exp_cnt = int((expiry_df["Days to Expiry"] <= 30).sum()) if not expiry_df.empty else 0
    return (
        f"Network Summary: **{high_cnt} high-risk stockout alerts**, **{exp_cnt} batches expiring within 30 days**, "
        f"and **{trf_cnt} constrained redistribution proposals** ready for review. Ask about a specific medicine, "
        f"facility, expiry, transfers, or procurement for details."
    )


def answer_supply_query(
    question: str,
    forecasts: pd.DataFrame,
    expiry_df: pd.DataFrame,
    redistribution_df: pd.DataFrame,
    procurement_df: pd.DataFrame,
    use_gemini: bool = True,
) -> tuple[str, str]:
    """Answer user supply-chain question using local deterministic intelligence, optionally enhanced via Gemini API.

    Returns:
        Tuple of (answer_markdown, engine_label).
    """
    deterministic = _local_copilot_answer(question, forecasts, expiry_df, redistribution_df, procurement_df)
    api_key = os.environ.get("GEMINI_API_KEY", "").strip() if use_gemini else ""
    if not api_key or not question.strip():
        return deterministic, "Explainable Rule Engine"

    # Build compact verified context for optional LLM synthesis
    top_risks = forecasts.head(5)[["Medicine", "Facility", "Total Stock", "Predicted Stockout (days)", "Risk Level"]].to_dict("records")
    top_trf = (
        redistribution_df.head(5)[["Proposal ID", "Medicine", "Transfer From", "Transfer To", "Suggested Units", "Transit (hrs)"]].to_dict("records")
        if not redistribution_df.empty
        else []
    )
    prompt = (
        "You are CuraFlow AI, a concise healthcare supply-chain advisor. Answer strictly using the verified data below.\n"
        f"Top Stockout Risks: {top_risks}\n"
        f"Top Redistribution Proposals: {top_trf}\n"
        f"Baseline Analysis: {deterministic}\n"
        f"User Question: {question[:400]}"
    )

    try:
        resp = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
            headers={"Content-Type": "application/json", "X-goog-api-key": api_key},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=6,
        )
        if resp.status_code == 200:
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            if text:
                return text, "Gemini + Rule Verification"
    except Exception:  # noqa: BLE001 - safe fallback to deterministic engine
        pass

    return deterministic, "Explainable Rule Engine (Fallback)"
