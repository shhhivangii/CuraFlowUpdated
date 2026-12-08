"""Predictive Stockout Intelligence using historical consumption, EWMA, and trend analysis."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, Tuple

import numpy as np
import pandas as pd

from medisync.config import HIGH_RISK_DAYS, MEDIUM_RISK_DAYS


def _compute_series_stats(series: np.ndarray, fallback_demand: float) -> Tuple[float, float, float, float]:
    """Compute EWMA demand, 7d avg, demand std dev, and recent trend % from daily consumption."""
    if series.size == 0:
        safe = max(0.0, float(fallback_demand))
        return safe, safe, round(safe * 0.25, 2), 0.0

    s = pd.Series(series, dtype=float)
    avg_7d = float(s.tail(7).mean())
    avg_prev_30d = float(s.iloc[-44:-14].mean()) if len(s) >= 44 else float(s.mean())
    ewma_val = float(s.ewm(span=14, adjust=False).mean().iloc[-1])

    # Blend EWMA with 7d signal while damping extreme single-week noise
    forecast_demand = max(0.1, round(0.65 * ewma_val + 0.35 * avg_7d, 2))
    std_dev = round(float(s.tail(30).std(ddof=0)), 2)

    if avg_prev_30d > 0:
        recent_14d = float(s.tail(14).mean())
        trend_pct = round(((recent_14d - avg_prev_30d) / avg_prev_30d) * 100.0, 1)
    else:
        trend_pct = 0.0

    return forecast_demand, round(avg_7d, 2), std_dev, trend_pct


def compute_stockout_forecasts(
    inventory: pd.DataFrame,
    history: pd.DataFrame | None = None,
    reference_date: date | None = None,
    high_risk_days: float = HIGH_RISK_DAYS,
    medium_risk_days: float = MEDIUM_RISK_DAYS,
) -> pd.DataFrame:
    """Forecast stockout timelines at facility-medicine level using historical consumption."""
    today = reference_date or date.today()
    if inventory.empty:
        return pd.DataFrame(
            columns=[
                "Medicine",
                "Category",
                "Facility",
                "Total Stock",
                "Minimum Stock",
                "Lead Time (days)",
                "Baseline Demand",
                "7d Avg Demand",
                "Forecast Demand",
                "Demand Trend (%)",
                "Demand StdDev",
                "Predicted Stockout (days)",
                "Conservative Stockout (days)",
                "Predicted Stockout Date",
                "Lead Time Breach",
                "Risk Level",
                "Unit Cost (₹)",
                "Cold Chain",
            ]
        )

    grouped = (
        inventory.groupby(["Medicine", "Facility"], as_index=False)
        .agg(
            {
                "Category": "first",
                "Stock": "sum",
                "Minimum Stock": "max",
                "Lead Time (days)": "max",
                "Daily Demand": "mean",
                "Unit Cost (₹)": "mean",
                "Cold Chain": "max",
            }
        )
        .rename(columns={"Stock": "Total Stock", "Daily Demand": "Baseline Demand"})
    )

    hist_lookup: Dict[Tuple[str, str], np.ndarray] = {}
    if history is not None and not history.empty:
        sorted_hist = history.sort_values("Date")
        for (med, fac), sub in sorted_hist.groupby(["Medicine", "Facility"]):
            hist_lookup[(str(med), str(fac))] = sub["Units Consumed"].to_numpy(dtype=float)

    forecasts = []
    for _, row in grouped.iterrows():
        key = (str(row["Medicine"]), str(row["Facility"]))
        series = hist_lookup.get(key, np.array([], dtype=float))
        forecast_d, avg_7d, std_d, trend_pct = _compute_series_stats(series, float(row["Baseline Demand"]))

        total_stock = float(row["Total Stock"])
        upper_demand = max(0.1, forecast_d + 1.645 * (std_d / np.sqrt(7.0)))
        days_est = round(total_stock / forecast_d, 1) if forecast_d > 0 else 999.0
        days_conservative = round(total_stock / upper_demand, 1) if upper_demand > 0 else 999.0

        days_for_date = min(int(round(days_est)), 3650)
        stockout_date = today + timedelta(days=days_for_date)
        lead_time = int(row["Lead Time (days)"])
        lead_breach = bool(days_est < lead_time)

        if days_est < high_risk_days or (lead_breach and days_est < medium_risk_days):
            risk = "High"
        elif days_est < medium_risk_days or total_stock < float(row["Minimum Stock"]) * 1.35:
            risk = "Medium"
        else:
            risk = "Low"

        forecasts.append(
            {
                "Medicine": row["Medicine"],
                "Category": row["Category"],
                "Facility": row["Facility"],
                "Total Stock": int(total_stock),
                "Minimum Stock": int(row["Minimum Stock"]),
                "Lead Time (days)": lead_time,
                "Baseline Demand": round(float(row["Baseline Demand"]), 2),
                "7d Avg Demand": avg_7d,
                "Forecast Demand": forecast_d,
                "Demand Trend (%)": trend_pct,
                "Demand StdDev": std_d,
                "Predicted Stockout (days)": days_est,
                "Conservative Stockout (days)": days_conservative,
                "Predicted Stockout Date": stockout_date,
                "Lead Time Breach": lead_breach,
                "Risk Level": risk,
                "Unit Cost (₹)": round(float(row["Unit Cost (₹)"]), 2),
                "Cold Chain": bool(row["Cold Chain"]),
            }
        )

    out = pd.DataFrame(forecasts)
    risk_order = {"High": 0, "Medium": 1, "Low": 2}
    out["_sort"] = out["Risk Level"].map(risk_order)
    out = out.sort_values(["_sort", "Predicted Stockout (days)"]).drop(columns=["_sort"]).reset_index(drop=True)
    return out


def project_stock_trajectory(
    current_stock: int,
    forecast_demand: float,
    std_dev: float,
    horizon_days: int = 30,
    reference_date: date | None = None,
) -> pd.DataFrame:
    """Build a day-by-day forward inventory projection with upper/lower uncertainty bounds."""
    today = reference_date or date.today()
    days = np.arange(0, horizon_days + 1)
    expected = np.maximum(0.0, current_stock - forecast_demand * days)
    uncertainty = 1.645 * std_dev * np.sqrt(days)
    lower_bound = np.maximum(0.0, expected - uncertainty)
    upper_bound = np.maximum(0.0, expected + uncertainty)

    return pd.DataFrame(
        {
            "Date": [today + timedelta(days=int(d)) for d in days],
            "Day": days,
            "Projected Stock": np.round(expected, 1),
            "Conservative Lower": np.round(lower_bound, 1),
            "Optimistic Upper": np.round(upper_bound, 1),
        }
    )
