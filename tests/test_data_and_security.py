"""Tests for synthetic data generation and security/input validation."""

import unittest
from datetime import date

import pandas as pd

from medisync.config import FACILITIES
from medisync.data_generator import generate_network_data
from medisync.security import escape_html, sanitize_dataframe_for_csv, validate_uploaded_csv


class TestDataAndSecurity(unittest.TestCase):
    def test_generate_network_data_reproducible_and_valid(self) -> None:
        ref = date(2026, 12, 7)
        inv1, hist1, fac1 = generate_network_data(seed=42, reference_date=ref)
        inv2, hist2, fac2 = generate_network_data(seed=42, reference_date=ref)
        pd.testing.assert_frame_equal(inv1, inv2)
        pd.testing.assert_frame_equal(hist1, hist2)
        self.assertEqual(len(fac1), len(FACILITIES))
        self.assertGreater(len(inv1), 20)
        self.assertGreater(len(hist1), 500)

        # Cold-chain medicines must only be stocked at cold-chain capable facilities
        cold_rows = inv1[inv1["Cold Chain"]]
        for fac_name in cold_rows["Facility"].unique():
            self.assertTrue(FACILITIES[fac_name].cold_chain_capable)

    def test_validate_uploaded_csv_accepts_valid_and_rejects_bad(self) -> None:
        valid_csv = (
            "Medicine,Category,Facility,Batch,Stock,Minimum Stock,Daily Demand,Lead Time (days),Expiry Date,Unit Cost (₹)\n"
            "Paracetamol 500 mg,Analgesic,City General Hospital,B-01,100,30,5.0,7,2027-03-01,6\n"
        ).encode("utf-8")
        ok, _, df = validate_uploaded_csv(valid_csv)
        self.assertTrue(ok)
        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)

        bad_neg = (
            "Medicine,Category,Facility,Batch,Stock,Minimum Stock,Daily Demand,Lead Time (days),Expiry Date,Unit Cost (₹)\n"
            "Paracetamol 500 mg,Analgesic,City General Hospital,B-01,-5,30,5.0,7,2027-03-01,6\n"
        ).encode("utf-8")
        ok_neg, msg_neg, _ = validate_uploaded_csv(bad_neg)
        self.assertFalse(ok_neg)
        self.assertIn("negative", msg_neg.lower())

        ok_missing, msg_missing, _ = validate_uploaded_csv(b"Medicine,Stock\nMedA,10\n")
        self.assertFalse(ok_missing)
        self.assertIn("Missing required columns", msg_missing)

    def test_html_escape_and_csv_formula_sanitization(self) -> None:
        self.assertEqual(escape_html("<script>alert(1)</script>"), "&lt;script&gt;alert(1)&lt;/script&gt;")
        df = pd.DataFrame({"Medicine": ["=CMD('calc')", "+SUM(A1)", "Normal Med"]})
        sanitized = sanitize_dataframe_for_csv(df)
        self.assertEqual(sanitized["Medicine"].tolist(), ["'=CMD('calc')", "'+SUM(A1)", "Normal Med"])


if __name__ == "__main__":
    unittest.main()
