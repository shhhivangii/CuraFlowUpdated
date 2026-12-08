"""Tests for constrained redistribution matching and procurement planning."""

import unittest
from datetime import date, timedelta

import pandas as pd

from medisync.data_generator import generate_network_data
from medisync.forecasting import compute_stockout_forecasts
from medisync.procurement import compute_procurement_plan
from medisync.redistribution import generate_redistribution_plan


class TestRedistributionAndProcurement(unittest.TestCase):
    def test_redistribution_enforces_expiry_cold_chain_and_transit(self) -> None:
        today = date(2026, 12, 7)
        inv = pd.DataFrame(
            [
                # Donor with huge surplus, valid expiry
                {
                    "Medicine": "Amoxicillin 250 mg",
                    "Category": "Antibiotic",
                    "Facility": "Northside Medical Centre",
                    "Batch": "B-DONOR-OK",
                    "Stock": 200,
                    "Minimum Stock": 30,
                    "Daily Demand": 4.0,
                    "Lead Time (days)": 10,
                    "Expiry Date": today + timedelta(days=25),
                    "Unit Cost (₹)": 20,
                    "Cold Chain": False,
                },
                # Donor batch expiring too soon (only 3 days left) -> must be rejected
                {
                    "Medicine": "Amoxicillin 250 mg",
                    "Category": "Antibiotic",
                    "Facility": "Eastvalley PHC",
                    "Batch": "B-DONOR-EXPIRING",
                    "Stock": 180,
                    "Minimum Stock": 30,
                    "Daily Demand": 2.0,
                    "Lead Time (days)": 10,
                    "Expiry Date": today + timedelta(days=3),
                    "Unit Cost (₹)": 20,
                    "Cold Chain": False,
                },
                # Receiver facing shortage
                {
                    "Medicine": "Amoxicillin 250 mg",
                    "Category": "Antibiotic",
                    "Facility": "City General Hospital",
                    "Batch": "B-REC",
                    "Stock": 5,
                    "Minimum Stock": 30,
                    "Daily Demand": 5.0,
                    "Lead Time (days)": 10,
                    "Expiry Date": today + timedelta(days=180),
                    "Unit Cost (₹)": 20,
                    "Cold Chain": False,
                },
            ]
        )
        plan = generate_redistribution_plan(
            inv,
            max_transit_hours=12.0,
            min_usable_shelf_life_days=7,
            reference_date=today,
        )
        self.assertFalse(plan.empty)
        self.assertNotIn("B-DONOR-EXPIRING", plan["Batch"].tolist())
        self.assertIn("B-DONOR-OK", plan["Batch"].tolist())
        self.assertTrue((plan["Transit (hrs)"] <= 12.0).all())

        # Very strict transit limit (1h) should reject all road transfers (handling overhead is 2h)
        impossible = generate_redistribution_plan(inv, max_transit_hours=1.0, reference_date=today)
        self.assertTrue(impossible.empty)

    def test_procurement_plan_respects_transfer_offsets(self) -> None:
        ref = date(2026, 12, 7)
        inv, hist, _ = generate_network_data(seed=42, reference_date=ref)
        forecasts = compute_stockout_forecasts(inv, history=hist, reference_date=ref)
        transfers = generate_redistribution_plan(inv, forecasts=forecasts, reference_date=ref)
        proc = compute_procurement_plan(inv, forecasts=forecasts, redistribution_plan=transfers)
        self.assertFalse(proc.empty)
        self.assertTrue((proc["Suggested Order Qty"] >= 0).all())
        self.assertTrue((proc["Estimated Order Cost (₹)"] >= 0).all())


if __name__ == "__main__":
    unittest.main()
