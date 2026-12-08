"""Smart Resource Redistribution matching surplus batches to shortages with expiry & transport constraints."""

from __future__ import annotations

import math
from datetime import date
from typing import Dict, List

import pandas as pd

from medisync.config import (
    AVG_TRANSPORT_SPEED_KMH,
    BASE_TRANSFER_FEE_INR,
    COST_PER_KM_INR,
    DISPATCH_HANDLING_HOURS,
    FACILITIES,
    MIN_USABLE_SHELF_LIFE_DAYS,
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return round(2.0 * r * math.asin(math.sqrt(a)), 1)


def estimate_transport_metrics(donor_facility: str, receiver_facility: str) -> Dict[str, float]:
    """Estimate road distance, transit hours, and transfer cost between two facilities."""
    if donor_facility == receiver_facility:
        return {"distance_km": 0.0, "transit_hours": 0.0, "transfer_cost_inr": 0.0}

    d_meta = FACILITIES.get(donor_facility)
    r_meta = FACILITIES.get(receiver_facility)
    if d_meta is None or r_meta is None:
        dist_km = 25.0
    else:
        # Road distance multiplier ~1.25x straight-line distance
        dist_km = round(haversine_km(d_meta.latitude, d_meta.longitude, r_meta.latitude, r_meta.longitude) * 1.25, 1)

    transit_hours = round(DISPATCH_HANDLING_HOURS + (dist_km / AVG_TRANSPORT_SPEED_KMH), 1)
    cost_inr = round(BASE_TRANSFER_FEE_INR + dist_km * COST_PER_KM_INR, 0)
    return {
        "distance_km": dist_km,
        "transit_hours": transit_hours,
        "transfer_cost_inr": cost_inr,
    }


def generate_redistribution_plan(
    inventory: pd.DataFrame,
    forecasts: pd.DataFrame | None = None,
    max_transit_hours: float = 12.0,
    min_usable_shelf_life_days: int = MIN_USABLE_SHELF_LIFE_DAYS,
    reference_date: date | None = None,
) -> pd.DataFrame:
    """Recommend constrained inter-facility transfers prioritizing expiring donor surplus and urgent deficits.

    Constraints enforced:
    1. Donor safety buffer: Donor facility retains at least Minimum Stock + 3 days of forecast demand.
    2. Expiry & shelf-life constraint: Donor batch must have enough remaining shelf life after transit,
       and transferred quantity is capped by what the receiver can consume before expiry.
    3. Transport constraint: Transit duration must not exceed ``max_transit_hours``.
    4. Cold-chain constraint: Cold-chain medicines only transfer to cold-chain capable facilities.
    """
    today = reference_date or date.today()
    columns = [
        "Proposal ID",
        "Medicine",
        "Category",
        "Batch",
        "Transfer From",
        "Transfer To",
        "Suggested Units",
        "Donor Days to Expiry",
        "Distance (km)",
        "Transit (hrs)",
        "Transfer Cost (₹)",
        "Wastage Saved (₹)",
        "Priority Score",
        "Rationale",
    ]
    if inventory.empty:
        return pd.DataFrame(columns=columns)

    inv = inventory.copy()
    inv["Days to Expiry"] = (pd.to_datetime(inv["Expiry Date"]) - pd.Timestamp(today)).dt.days.astype(int)

    demand_lookup: Dict[tuple[str, str], float] = {}
    if forecasts is not None and not forecasts.empty:
        for _, r in forecasts.iterrows():
            demand_lookup[(str(r["Medicine"]), str(r["Facility"]))] = float(r["Forecast Demand"])

    # Aggregate facility-level need per medicine
    fac_totals = (
        inv.groupby(["Medicine", "Facility"], as_index=False)
        .agg(
            {
                "Category": "first",
                "Stock": "sum",
                "Minimum Stock": "max",
                "Daily Demand": "mean",
                "Lead Time (days)": "max",
                "Unit Cost (₹)": "mean",
                "Cold Chain": "max",
            }
        )
    )

    proposals: List[Dict[str, object]] = []
    proposal_counter = 1

    for med, med_fac_df in fac_totals.groupby("Medicine"):
        med_batches = inv[inv["Medicine"] == med].sort_values(["Days to Expiry", "Stock"], ascending=[True, False])
        cold_required = bool(med_fac_df["Cold Chain"].max())

        # Identify receivers needing replenishment (below 1.25x min stock or < 10 days coverage)
        receivers = []
        for _, r in med_fac_df.iterrows():
            fac = str(r["Facility"])
            if cold_required and fac in FACILITIES and not FACILITIES[fac].cold_chain_capable:
                continue
            d_rate = demand_lookup.get((str(med), fac), float(r["Daily Demand"]))
            target_stock = max(int(r["Minimum Stock"] * 1.25), int(math.ceil(d_rate * min(14, int(r["Lead Time (days)"])))))
            deficit = max(0, target_stock - int(r["Stock"]))
            days_cov = (int(r["Stock"]) / d_rate) if d_rate > 0 else 999.0
            if int(r["Stock"]) < int(r["Minimum Stock"]) or days_cov < 10.0:
                if deficit > 0:
                    receivers.append({"Facility": fac, "Need": deficit, "Demand": d_rate, "DaysCov": days_cov})

        if not receivers:
            continue

        # Sort receivers most urgent first
        receivers.sort(key=lambda x: (x["DaysCov"], -x["Need"]))

        # Compute available donor facility surplus above safety reserve
        donor_reserve_remaining: Dict[str, int] = {}
        for _, d_fac in med_fac_df.iterrows():
            fac = str(d_fac["Facility"])
            d_rate = demand_lookup.get((str(med), fac), float(d_fac["Daily Demand"]))
            safety_reserve = int(math.ceil(float(d_fac["Minimum Stock"]) + d_rate * 3.0))
            donor_reserve_remaining[fac] = max(0, int(d_fac["Stock"]) - safety_reserve)

        for rec in receivers:
            remaining_need = int(rec["Need"])
            if remaining_need <= 0:
                continue

            # Evaluate candidate donor batches (FEFO: earliest valid expiry first)
            candidates = []
            for b_idx, batch in med_batches.iterrows():
                donor_fac = str(batch["Facility"])
                if donor_fac == rec["Facility"]:
                    continue
                avail_fac_surplus = donor_reserve_remaining.get(donor_fac, 0)
                if avail_fac_surplus <= 0 or int(batch["Stock"]) <= 0:
                    continue

                transport = estimate_transport_metrics(donor_fac, rec["Facility"])
                if transport["transit_hours"] > max_transit_hours:
                    continue

                transit_days = math.ceil(transport["transit_hours"] / 24.0)
                days_to_exp = int(batch["Days to Expiry"])
                usable_days_at_receiver = days_to_exp - transit_days
                if usable_days_at_receiver < min_usable_shelf_life_days:
                    continue

                max_consumable = max(1, int(math.floor(rec["Demand"] * usable_days_at_receiver)))
                sendable = min(remaining_need, avail_fac_surplus, int(batch["Stock"]), max_consumable)
                if sendable <= 0:
                    continue

                # Priority favors urgent receivers, shorter transit, and batches approaching expiry (wastage saved)
                expiry_urgency_bonus = max(0.0, (60 - min(days_to_exp, 60)) * 1.5)
                shortage_urgency = max(0.0, (14.0 - min(rec["DaysCov"], 14.0)) * 5.0)
                score = round(shortage_urgency + expiry_urgency_bonus - transport["transit_hours"] * 1.2, 1)

                candidates.append((score, b_idx, batch, sendable, transport, days_to_exp))

            candidates.sort(key=lambda x: x[0], reverse=True)
            for score, b_idx, batch, sendable, transport, days_to_exp in candidates:
                if remaining_need <= 0:
                    break
                donor_fac = str(batch["Facility"])
                actual_send = min(sendable, remaining_need, donor_reserve_remaining.get(donor_fac, 0))
                if actual_send <= 0:
                    continue

                donor_reserve_remaining[donor_fac] -= actual_send
                med_batches.loc[b_idx, "Stock"] -= actual_send
                remaining_need -= actual_send

                unit_cost = float(batch["Unit Cost (₹)"])
                wastage_saved = round(actual_send * unit_cost, 0) if days_to_exp <= 45 else 0.0
                rationale = (
                    f"Receiver has {rec['DaysCov']:.1f}d stock; donor holds surplus "
                    f"({days_to_exp}d to expiry, {transport['transit_hours']}h transit)."
                )

                proposals.append(
                    {
                        "Proposal ID": f"TRF-{proposal_counter:03d}",
                        "Medicine": med,
                        "Category": batch["Category"],
                        "Batch": batch["Batch"],
                        "Transfer From": donor_fac,
                        "Transfer To": rec["Facility"],
                        "Suggested Units": int(actual_send),
                        "Donor Days to Expiry": days_to_exp,
                        "Distance (km)": transport["distance_km"],
                        "Transit (hrs)": transport["transit_hours"],
                        "Transfer Cost (₹)": int(transport["transfer_cost_inr"]),
                        "Wastage Saved (₹)": int(wastage_saved),
                        "Priority Score": score,
                        "Rationale": rationale,
                    }
                )
                proposal_counter += 1

    if not proposals:
        return pd.DataFrame(columns=columns)

    return pd.DataFrame(proposals).sort_values("Priority Score", ascending=False).reset_index(drop=True)
