"""Tests for Explainable AI Decision Insights and What-if Simulator."""

import unittest
from datetime import date

from medisync.data_generator import generate_network_data
from medisync.expiry import analyze_expiry_risk
from medisync.forecasting import compute_stockout_forecasts
from medisync.insights import answer_supply_query, generate_decision_insights
from medisync.procurement import compute_procurement_plan
from medisync.redistribution import generate_redistribution_plan
from medisync.simulator import run_what_if_simulation


class TestInsightsAndSimulator(unittest.TestCase):
    def setUp(self) -> None:
        ref = date(2026, 12, 7)
        self.inv, self.hist, _ = generate_network_data(seed=42, reference_date=ref)
        self.fc = compute_stockout_forecasts(self.inv, history=self.hist, reference_date=ref)
        self.exp = analyze_expiry_risk(self.inv, forecasts=self.fc, reference_date=ref)
        self.trf = generate_redistribution_plan(self.inv, forecasts=self.fc, reference_date=ref)
        self.proc = compute_procurement_plan(self.inv, forecasts=self.fc, redistribution_plan=self.trf)

    def test_decision_insights_and_copilot(self) -> None:
        insights = generate_decision_insights(self.fc, self.exp, self.trf, self.proc)
        self.assertGreater(len(insights), 0)
        for item in insights:
            self.assertIn("Why", item)
            self.assertIn("Affected", item)
            self.assertIn("Action", item)

        ans, engine = answer_supply_query("Which batches are expiring soon?", self.fc, self.exp, self.trf, self.proc)
        self.assertTrue(len(ans) > 10)
        self.assertIn("Rule Engine", engine)

    def test_what_if_simulator_increases_risk_on_surge(self) -> None:
        _, base_sum = run_what_if_simulation(self.inv, self.fc, demand_change_pct=0, supplier_delay_days=0)
        _, surge_sum = run_what_if_simulation(self.inv, self.fc, demand_change_pct=100, supplier_delay_days=14)
        self.assertGreaterEqual(surge_sum["stressed_breaches"], base_sum["stressed_breaches"])


if __name__ == "__main__":
    unittest.main()
