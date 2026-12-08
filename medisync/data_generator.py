"""Reproducible synthetic healthcare supply-chain & historical consumption generator."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from medisync.config import (
    EXPIRY_WARNING_DAYS,
    FACILITIES,
    HISTORY_DAYS,
    MEDICINE_CATALOG,
)


def enrich_inventory_metrics(inventory: pd.DataFrame, reference_date: date | None = None) -> pd.DataFrame:
    """Add baseline derived columns (Days of Stock, Stock Status, Expiry Status) to an inventory table."""
    today = reference_date or date.today()
    inv = inventory.copy()
    demand = inv["Daily Demand"].replace(0, np.nan)
    inv["Days of Stock"] = (inv["Stock"] / demand).fillna(999.0).round(1)
    inv["Stock Status"] = np.where(
        inv["Stock"] < inv["Minimum Stock"],
        "Critical",
        np.where(inv["Stock"] < inv["Minimum Stock"] * 1.5, "Low", "Healthy"),
    )
    days_to_exp = (pd.to_datetime(inv["Expiry Date"]) - pd.Timestamp(today)).dt.days
    inv["Days to Expiry"] = days_to_exp.astype(int)
    inv["Expiry Status"] = np.where(
        inv["Days to Expiry"] < 0,
        "Expired",
        np.where(inv["Days to Expiry"] <= EXPIRY_WARNING_DAYS, "Expiring soon", "Valid"),
    )
    return inv


def generate_network_data(
    seed: int = 42,
    reference_date: date | None = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate synthetic batch inventory, 90-day daily consumption history, and facility metadata.

    The distribution intentionally creates realistic last-mile imbalances: some clinics face
    imminent stockouts while nearby facilities hold surplus or soon-to-expire batches.
    """
    today = reference_date or date.today()
    rng = np.random.default_rng(seed)
    facility_names = list(FACILITIES.keys())

    inventory_rows: List[Dict[str, object]] = []
    history_rows: List[Dict[str, object]] = []

    # Asymmetric allocation patterns so realistic shortages & surpluses exist across facilities
    patterns = [
        [0.06, 0.44, 0.14, 0.24, 0.12],
        [0.38, 0.08, 0.28, 0.07, 0.19],
        [0.12, 0.16, 0.06, 0.40, 0.26],
        [0.30, 0.26, 0.22, 0.15, 0.07],
    ]

    for med_idx, (name, category, total_stock, min_stock, lead_days, unit_cost, cold_chain) in enumerate(
        MEDICINE_CATALOG
    ):
        weights = patterns[med_idx % len(patterns)]
        splits = rng.multinomial(total_stock, weights)

        for fac_idx, fac_name in enumerate(facility_names):
            fac_meta = FACILITIES[fac_name]
            # Cold-chain medicines are only stocked at cold-chain capable facilities (or in minimal emergency buffer)
            if cold_chain and not fac_meta.cold_chain_capable:
                continue

            qty = int(splits[fac_idx])
            base_demand = float(rng.uniform(1.8, 7.2))
            if fac_meta.facility_type == "Tertiary Hub":
                base_demand *= 1.35
            elif fac_meta.facility_type in ("Rural Clinic", "Last-Mile Dispensary"):
                base_demand *= 0.8

            # Trend: select items show recent demand acceleration (e.g. seasonal outbreak / clinic surge)
            trend_slope = float(rng.uniform(-0.008, 0.045)) if (med_idx + fac_idx) % 3 == 0 else float(
                rng.uniform(-0.005, 0.012)
            )

            # Generate 90-day historical consumption
            dates = [today - timedelta(days=HISTORY_DAYS - 1 - d) for d in range(HISTORY_DAYS)]
            day_indices = np.arange(HISTORY_DAYS, dtype=float)
            weekly_wave = 1.0 + 0.12 * np.sin(2 * np.pi * day_indices / 7.0)
            mean_series = np.maximum(0.4, (base_demand + trend_slope * day_indices) * weekly_wave)
            consumed_series = rng.poisson(lam=mean_series)

            for d_obj, used in zip(dates, consumed_series):
                history_rows.append(
                    {
                        "Date": d_obj,
                        "Medicine": name,
                        "Facility": fac_name,
                        "Units Consumed": int(used),
                    }
                )

            recent_avg = round(float(np.mean(consumed_series[-14:])), 2)

            # Create primary batch; for surplus facilities sometimes split into an older expiring batch + newer batch
            if qty > min_stock * 1.8 and (med_idx + fac_idx) % 2 == 0:
                older_qty = int(round(qty * 0.42))
                newer_qty = qty - older_qty
                older_exp = today + timedelta(days=int(rng.integers(14, 28)))
                newer_exp = today + timedelta(days=int(rng.integers(140, 360)))
                batches = [
                    (f"B-{med_idx+1:02d}-{fac_idx+1:02d}A", older_qty, older_exp),
                    (f"B-{med_idx+1:02d}-{fac_idx+1:02d}B", newer_qty, newer_exp),
                ]
            else:
                # Ensure a couple of tight-expiry cases and healthy cases
                if qty > min_stock * 1.4 and fac_idx == 1 and med_idx % 4 == 0:
                    exp_days = int(rng.integers(16, 29))
                else:
                    exp_days = int(rng.integers(45, 380))
                batches = [(f"B-{med_idx+1:02d}-{fac_idx+1:02d}", qty, today + timedelta(days=exp_days))]

            for batch_id, batch_qty, exp_date in batches:
                inventory_rows.append(
                    {
                        "Medicine": name,
                        "Category": category,
                        "Facility": fac_name,
                        "Batch": batch_id,
                        "Stock": int(batch_qty),
                        "Minimum Stock": int(min_stock),
                        "Daily Demand": recent_avg,
                        "Lead Time (days)": int(lead_days),
                        "Expiry Date": exp_date,
                        "Unit Cost (₹)": int(unit_cost),
                        "Cold Chain": bool(cold_chain),
                    }
                )

    inv_df = enrich_inventory_metrics(pd.DataFrame(inventory_rows), reference_date=today)
    hist_df = pd.DataFrame(history_rows)
    fac_df = pd.DataFrame(
        [
            {
                "Facility": meta.name,
                "Type": meta.facility_type,
                "Latitude": meta.latitude,
                "Longitude": meta.longitude,
                "Cold Chain": meta.cold_chain_capable,
                "Service Population": meta.service_population,
            }
            for meta in FACILITIES.values()
        ]
    )
    return inv_df, hist_df, fac_df
