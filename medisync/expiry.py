"""Medicine Expiry Intelligence and FEFO (First-Expired, First-Out) wastage analysis."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from medisync.config import EXPIRY_CRITICAL_DAYS, EXPIRY_WARNING_DAYS, EXPIRY_WATCH_DAYS


def analyze_expiry_risk(
    inventory: pd.DataFrame,
    forecasts: pd.DataFrame | None = None,
    horizon_days: int = EXPIRY_WARNING_DAYS,
    reference_date: date | None = None,
) -> pd.DataFrame:
    """Evaluate batch-level expiry risk, FEFO priority, and potential wastage before consumption."""
    today = reference_date or date.today()
    if inventory.empty:
        return pd.DataFrame()

    df = inventory.copy()
    if forecasts is not None and not forecasts.empty:
        demand_map = forecasts.set_index(["Medicine", "Facility"])["Forecast Demand"].to_dict()
        df["Effective Demand"] = [
            float(demand_map.get((m, f), d))
            for m, f, d in zip(df["Medicine"], df["Facility"], df["Daily Demand"])
        ]
    else:
        df["Effective Demand"] = df["Daily Demand"].astype(float)

    df["Days to Expiry"] = (pd.to_datetime(df["Expiry Date"]) - pd.Timestamp(today)).dt.days.astype(int)
    df = df.sort_values(["Facility", "Medicine", "Days to Expiry", "Batch"]).reset_index(drop=True)

    # Compute cumulative FEFO consumption ahead of each batch within the same facility & medicine
    fefo_ranks = []
    expected_consumed_list = []
    excess_list = []

    for (_, _), grp in df.groupby(["Facility", "Medicine"], sort=False):
        prior_units = 0
        for rank_idx, (_, row) in enumerate(grp.iterrows(), start=1):
            days_left = max(0, int(row["Days to Expiry"]))
            total_demand_window = float(row["Effective Demand"]) * days_left
            # Earlier-expiring batches are consumed first under FEFO
            remaining_capacity_for_batch = max(0.0, total_demand_window - prior_units)
            expected_used = int(min(int(row["Stock"]), round(remaining_capacity_for_batch)))
            excess = max(0, int(row["Stock"]) - expected_used)
            prior_units += int(row["Stock"])

            fefo_ranks.append((row.name, rank_idx, expected_used, excess))

    rank_df = pd.DataFrame(
        fefo_ranks,
        columns=["_idx", "FEFO Rank", "Expected Consumption", "Potential Excess Units"],
    ).set_index("_idx")
    df = df.join(rank_df)

    df["Value at Risk (₹)"] = (df["Potential Excess Units"] * df["Unit Cost (₹)"]).round(0).astype(int)
    df["Expiry Risk Tier"] = np.where(
        df["Days to Expiry"] < 0,
        "Expired",
        np.where(
            df["Days to Expiry"] <= EXPIRY_CRITICAL_DAYS,
            f"Critical (≤{EXPIRY_CRITICAL_DAYS}d)",
            np.where(
                df["Days to Expiry"] <= horizon_days,
                f"Warning (≤{horizon_days}d)",
                np.where(df["Days to Expiry"] <= EXPIRY_WATCH_DAYS, f"Watch (≤{EXPIRY_WATCH_DAYS}d)", "Healthy"),
            ),
        ),
    )

    df["Expiry Recommendation"] = np.where(
        df["Days to Expiry"] < 0,
        "Quarantine & safe disposal required",
        np.where(
            (df["Days to Expiry"] <= horizon_days) & (df["Potential Excess Units"] > 0),
            "Urgent: Prioritize FEFO & redistribute excess",
            np.where(
                df["Days to Expiry"] <= horizon_days,
                "Prioritize FEFO dispensing",
                np.where(
                    df["Potential Excess Units"] > 0,
                    "Candidate for proactive redistribution",
                    "Monitor normally",
                ),
            ),
        ),
    )

    return df.sort_values(["Days to Expiry", "Value at Risk (₹)"], ascending=[True, False]).reset_index(drop=True)
