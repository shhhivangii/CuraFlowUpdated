"""Integration and UI module smoke tests for CuraFlow."""

import py_compile
import unittest
from datetime import date
from pathlib import Path

from medisync.config import PALETTE
from medisync.data_generator import enrich_inventory_metrics, generate_network_data
from medisync.expiry import analyze_expiry_risk
from medisync.forecasting import compute_stockout_forecasts, project_stock_trajectory
from medisync.insights import answer_supply_query, generate_decision_insights
from medisync.procurement import compute_procurement_plan
from medisync.redistribution import generate_redistribution_plan
from medisync.simulator import run_what_if_simulation
from ui.styles import APP_CSS, expiry_pill_html, format_status_label, stock_pill_html


ROOT = Path(__file__).resolve().parent.parent


class TestAppIntegrationSmoke(unittest.TestCase):
    def test_all_python_files_compile_cleanly(self) -> None:
        py_files = [
            p
            for p in ROOT.rglob("*.py")
            if "__pycache__" not in p.parts and ".venv" not in p.parts
        ]
        self.assertGreater(len(py_files), 10)
        for path in py_files:
            py_compile.compile(str(path), doraise=True)

    def test_curaflow_palette_and_ui_pills(self) -> None:
        import ui.views as views

        self.assertEqual(PALETTE["deep_navy"], "#101E35")
        self.assertEqual(PALETTE["dark_blue"], "#19365B")
        self.assertEqual(PALETTE["steel_blue"], "#315C85")
        self.assertEqual(PALETTE["pale_blue"], "#DCE8F5")
        self.assertEqual(PALETTE["critical"], "#C94B50")
        self.assertEqual(PALETTE["healthy"], "#39866B")
        self.assertNotIn("purple", APP_CSS.lower())
        self.assertNotIn("violet", APP_CSS.lower())

        self.assertIn("cf-pill-red", stock_pill_html("Critical", 12))
        self.assertIn("cf-pill-blue", stock_pill_html("Low", 40))
        self.assertIn("cf-pill-green", stock_pill_html("Healthy", 120))
        self.assertIn("cf-pill-amber", expiry_pill_html("2026-12-20", 13))
        self.assertTrue(callable(views.render_settings))
        self.assertEqual(format_status_label("Critical"), "🔴 Critical")

    def test_full_end_to_end_pipeline(self) -> None:
        ref = date(2026, 12, 7)
        inv, hist, fac = generate_network_data(seed=42, reference_date=ref)
        enriched = enrich_inventory_metrics(inv, reference_date=ref)
        forecasts = compute_stockout_forecasts(enriched, history=hist, reference_date=ref)
        expiry = analyze_expiry_risk(enriched, forecasts=forecasts, reference_date=ref)
        redistribution = generate_redistribution_plan(enriched, forecasts=forecasts, reference_date=ref)
        procurement = compute_procurement_plan(enriched, forecasts=forecasts, redistribution_plan=redistribution)
        insights = generate_decision_insights(forecasts, expiry, redistribution, procurement)
        sim_df, sim_summary = run_what_if_simulation(
            enriched, forecasts=forecasts, demand_change_pct=30, supplier_delay_days=7
        )
        traj = project_stock_trajectory(100, 4.5, 1.1, horizon_days=30, reference_date=ref)
        copilot_reply, _ = answer_supply_query(
            "Summarize transfer priorities", forecasts, expiry, redistribution, procurement
        )

        self.assertFalse(fac.empty)
        self.assertFalse(forecasts.empty)
        self.assertFalse(expiry.empty)
        self.assertFalse(procurement.empty)
        self.assertGreater(len(insights), 0)
        self.assertFalse(sim_df.empty)
        self.assertGreaterEqual(sim_summary["stressed_breaches"], 0)
        self.assertEqual(len(traj), 31)
        self.assertTrue(len(copilot_reply) > 10)


if __name__ == "__main__":
    unittest.main()
