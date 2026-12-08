"""Project structure and repository compliance checks."""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class TestProjectCompliance(unittest.TestCase):
    def test_required_files_exist(self) -> None:
        required = [
            "app.py",
            "requirements.txt",
            "README.md",
            "Dockerfile",
            ".gitignore",
            ".streamlit/config.toml",
            "medisync/__init__.py",
            "medisync/config.py",
            "medisync/data_generator.py",
            "medisync/forecasting.py",
            "medisync/expiry.py",
            "medisync/redistribution.py",
            "medisync/procurement.py",
            "medisync/insights.py",
            "medisync/simulator.py",
            "medisync/security.py",
            "ui/styles.py",
            "ui/views.py",
        ]
        for rel in required:
            self.assertTrue((ROOT / rel).exists(), f"Missing required project file: {rel}")

    def test_repo_size_under_10mb(self) -> None:
        total_bytes = sum(
            p.stat().st_size
            for p in ROOT.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and ".git" not in p.parts
        )
        self.assertLess(total_bytes, 10 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
