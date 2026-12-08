"""Tests for Predictive Stockout Intelligence and Expiry/FEFO analysis."""

import unittest
from datetime import date, timedelta

import pandas as pd

from medisync.data_generator import generate_network_data
from medisync.expiry import analyze_expiry_risk
from medisync.forecasting import compute_stockout_forecasts, project_stock_trajectory


class TestForecastingAndExpiry(unittest.TestCase):
    def test_forecasting_outputs_and_zero_demand_handling(self) -> None:
        ref = date(2026, 12, 7)
        inv, hist, _ = generate_network_data(seed=42, reference_date=ref)
        forecasts = compute_stockout_forecasts(inv, history=hist, reference_date=ref)
        self.assertFalse(forecasts.empty)
        self.assertTrue(set(forecasts["Risk Level"]).issubset({"High", "Medium", "Low"}))

        # Edge case: zero daily demand without history should not divide by zero
        zero_inv = inv.head(1).copy()
        zero_inv["Daily Demand"] = 0.0
        zero_fc = compute_stockout_forecasts(zero_inv, history=None, reference_date=ref)
        self.assertEqual(float(zero_fc.iloc[0]["Predicted Stockout (days)"]), 999.0)

    def test_stock_trajectory_monotonic_non_negative(self) -> None:
        traj = project_stock_trajectory(current_stock=50, forecast_demand=5.0, std_dev=1.2, horizon_days=15)
        self.assertEqual(len(traj), 16)
        self.assertEqual(float(traj.iloc[0]["Projected Stock"]), 50.0)
        self.assertEqual(float(traj.iloc[10]["Projected Stock"]), 0.0)
        self.assertTrue((traj["Projected Stock"] >= 0).all())
        self.assertTrue((traj["Conservative Lower"] >= 0).all())

    def test_expiry_fefo_ranking_and_excess_calculation(self) -> None:
        today = date(2026, 12, 7)
        inv = pd.DataFrame(
            [
                {
                    "Medicine": "TestMed",
                    "Category": "Analgesic",
                    "Facility": "City General Hospital",
                    "Batch": "B-EARLY",
                    "Stock": 100,
                    "Minimum Stock": 20,
                    "Daily Demand": 5.0,
                    "Lead Time (days)": 7,
                    "Expiry Date": today + timedelta(days=10),
                    "Unit Cost (₹)": 10,
                    "Cold Chain": False,
                },
                {
                    "Medicine": "TestMed",
                    "Category": "Analgesic",
                    "Facility": "City General Hospital",
                    "Batch": "B-LATE",
                    "Stock": 100,
                    "Minimum Stock": 20,
                    "Daily Demand": 5.0,
                    "Lead Time (days)": 7,
                    "Expiry Date": today + timedelta(days=60),
                    "Unit Cost (₹)": 10,
                    "Cold Chain": False,
                },
            ]
        )
        exp_df = analyze_expiry_risk(inv, horizon_days=30, reference_date=today)
        early = exp_df[exp_df["Batch"] == "B-EARLY"].iloc[0]
        self.assertEqual(int(early["FEFO Rank"]), 1)
        # 5/day * 10 days = 50 consumed before expiry -> 50 excess units
        self.assertEqual(int(early["Expected Consumption"]), 50)
        self.assertEqual(int(early["Potential Excess Units"]), 50)
        self.assertEqual(int(early["Value at Risk (₹)"]), 500)


if __name__ == "__main__":
    unittest.main()
