"""Intelligent Procurement Planning with safety stock, lead-time demand, and transfer offsets."""

from __future__ import annotations

import math
from typing import Dict

import numpy as np
import pandas as pd

from medisync.config import DEFAULT_COVERAGE_DAYS


def compute_procurement_plan(
    inventory: pd.DataFrame,
    forecasts: pd.DataFrame | None = None,
    redistribution_plan: pd.DataFrame | None = None,
    coverage_days: int = DEFAULT_COVERAGE_DAYS,
    apply_transfer_offsets: bool = True,
) -> pd.DataFrame:
    """Compute purchase recommendations per medicine across the network.

    Incorporates trend-adjusted demand, demand volatility safety stock, supplier lead time,
    and optional inbound/outbound redistribution balancing.
    """
    if inventory.empty:
        return pd.DataFrame()

    if forecasts is not None and not forecasts.empty:
        base = forecasts.copy()
        base["Stock"] = base["Total Stock"]
        base["Daily Demand"] = base["Forecast Demand"]
    else:
        base = (
            inventory.groupby(["Medicine", "Facility"], as_index=False)
            .agg(
                {
                    "Category": "first",
                    "Stock": "sum",
                    "Minimum Stock": "max",
                    "Lead Time (days)": "max",
                    "Daily Demand": "mean",
                    "Unit Cost (₹)": "mean",
                }
            )
        )
        base["Demand StdDev"] = (base["Daily Demand"] * 0.25).round(2)
        base["Predicted Stockout (days)"] = np.where(
            base["Daily Demand"] > 0, (base["Stock"] / base["Daily Demand"]).round(1), 999.0
        )

    # Offset effective facility stock if approved/planned transfers rebalance stock
    net_transfer_by_fac: Dict[tuple[str, str], int] = {}
    if apply_transfer_offsets and redistribution_plan is not None and not redistribution_plan.empty:
        for _, tr in redistribution_plan.iterrows():
            med = str(tr["Medicine"])
            qty = int(tr["Suggested Units"])
            net_transfer_by_fac[(med, str(tr["Transfer From"]))] = (
                net_transfer_by_fac.get((med, str(tr["Transfer From"])), 0) - qty
            )
            net_transfer_by_fac[(med, str(tr["Transfer To"]))] = (
                net_transfer_by_fac.get((med, str(tr["Transfer To"])), 0) + qty
            )

    base["Net Transfer Offset"] = [
        net_transfer_by_fac.get((str(m), str(f)), 0) for m, f in zip(base["Medicine"], base["Facility"])
    ]
    base["Effective Stock"] = (base["Stock"] + base["Net Transfer Offset"]).clip(lower=0)

    # Aggregate to network procurement orders per medicine
    net = (
        base.groupby("Medicine", as_index=False)
        .agg(
            {
                "Category": "first",
                "Stock": "sum",
                "Effective Stock": "sum",
                "Daily Demand": "sum",
                "Demand StdDev": lambda s: float(np.sqrt(np.sum(np.square(s)))),
                "Minimum Stock": "sum",
                "Lead Time (days)": "max",
                "Unit Cost (₹)": "mean",
                "Predicted Stockout (days)": "min",
            }
        )
        .rename(
            columns={
                "Stock": "Current Network Stock",
                "Daily Demand": "Network Daily Demand",
                "Predicted Stockout (days)": "Worst Facility Coverage (days)",
            }
        )
    )

    safety_stocks = []
    reorder_points = []
    suggested_orders = []
    urgencies = []

    for _, row in net.iterrows():
        demand = float(row["Network Daily Demand"])
        std_d = float(row["Demand StdDev"])
        lead = int(row["Lead Time (days)"])
        min_stock = int(row["Minimum Stock"])
        eff_stock = int(row["Effective Stock"])

        # 95% service-level safety stock during lead time
        z_safety = int(math.ceil(1.645 * std_d * math.sqrt(max(1, lead))))
        safety = max(min_stock, z_safety)
        rop = int(math.ceil(demand * lead + safety))
        target_level = int(math.ceil(demand * (coverage_days + lead) + safety))
        order_qty = max(0, target_level - eff_stock) if eff_stock <= rop else 0

        if row["Worst Facility Coverage (days)"] < lead or eff_stock < rop * 0.75:
            urgency = "Immediate Order"
        elif order_qty > 0:
            urgency = "Order This Week"
        elif eff_stock < target_level * 0.9:
            urgency = "Scheduled"
        else:
            urgency = "Adequate"

        safety_stocks.append(safety)
        reorder_points.append(rop)
        suggested_orders.append(order_qty)
        urgencies.append(urgency)

    net["Network Daily Demand"] = net["Network Daily Demand"].round(1)
    net["Safety Stock"] = safety_stocks
    net["Reorder Point"] = reorder_points
    net["Suggested Order Qty"] = suggested_orders
    net["Unit Cost (₹)"] = net["Unit Cost (₹)"].round(0).astype(int)
    net["Estimated Order Cost (₹)"] = (net["Suggested Order Qty"] * net["Unit Cost (₹)"]).astype(int)
    net["Urgency"] = urgencies

    urgency_rank = {"Immediate Order": 0, "Order This Week": 1, "Scheduled": 2, "Adequate": 3}
    net["_rank"] = net["Urgency"].map(urgency_rank)
    net = net.sort_values(["_rank", "Estimated Order Cost (₹)"], ascending=[True, False]).drop(columns=["_rank"])
    return net.drop(columns=["Demand StdDev"]).reset_index(drop=True)
