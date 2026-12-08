"""What-If Resilience and Supply Shock Simulator."""

from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import pandas as pd

from medisync.redistribution import generate_redistribution_plan


def run_what_if_simulation(
    inventory: pd.DataFrame,
    forecasts: pd.DataFrame,
    demand_change_pct: int = 20,
    supplier_delay_days: int = 5,
    max_transit_hours: float = 12.0,
) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Simulate demand spikes and supplier delays on stockout risk and transfer demand."""
    if forecasts.empty:
        return pd.DataFrame(), {"baseline_breaches": 0, "stressed_breaches": 0, "new_breaches": 0, "transfer_units": 0}

    df = forecasts.copy()
    factor = max(0.2, 1.0 + demand_change_pct / 100.0)
    df["Stressed Demand"] = (df["Forecast Demand"] * factor).round(2)
    df["Stressed Coverage (days)"] = np.where(
        df["Stressed Demand"] > 0, (df["Total Stock"] / df["Stressed Demand"]).round(1), 999.0
    )
    df["Adjusted Lead Time (days)"] = df["Lead Time (days)"] + int(supplier_delay_days)
    df["Scenario Risk"] = np.where(
        df["Stressed Coverage (days)"] < df["Adjusted Lead Time (days)"],
        "At risk before delivery",
        np.where(
            df["Stressed Coverage (days)"] < df["Adjusted Lead Time (days)"] + 7,
            "Watch",
            "Covered",
        ),
    )

    # Recompute constrained transfers under stressed demand
    stressed_forecasts = df.copy()
    stressed_forecasts["Forecast Demand"] = df["Stressed Demand"]
    stressed_trf = generate_redistribution_plan(
        inventory, forecasts=stressed_forecasts, max_transit_hours=max_transit_hours
    )

    baseline_breaches = int(df["Lead Time Breach"].sum())
    stressed_breaches = int((df["Scenario Risk"] == "At risk before delivery").sum())
    summary = {
        "baseline_breaches": baseline_breaches,
        "stressed_breaches": stressed_breaches,
        "new_breaches": stressed_breaches - baseline_breaches,
        "transfer_units": int(stressed_trf["Suggested Units"].sum()) if not stressed_trf.empty else 0,
    }
    return df.sort_values("Stressed Coverage (days)").reset_index(drop=True), summary
