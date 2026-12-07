import tempfile
import unittest
from pathlib import Path

from scripts.run_lab7 import clear_previous_reports, validate_environment


class Lab7RunnerTests(unittest.TestCase):
    def test_removes_stale_reports_before_commands_and_preserves_unrelated_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stale = [
                "reports/e2e/html/index.html",
                "reports/e2e/artifacts/trace.zip",
                "reports/backend/coverage.xml",
                "reports/test-results.html",
                "frontend/reports/junit.xml",
                "frontend/coverage/coverage-summary.json",
            ]
            for name in stale + ["reports/notes.txt"]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("previous run", encoding="utf-8")
            clear_previous_reports(root)
            for name in stale:
                self.assertFalse((root / name).exists(), name)
            self.assertTrue((root / "reports/notes.txt").exists())

    def test_refuses_working_database_before_running_migrations(self):
        with self.assertRaises(ValueError):
            validate_environment(
                {"DATABASE_URL": "postgresql://user:pass@db/production"}
            )

    def test_accepts_separate_test_databases(self):
        validate_environment(
            {
                "DATABASE_URL": "postgresql+psycopg://test:test@unit-db/volunteering_test",
                "TEST_DATABASE_URL": "postgresql+psycopg://test:test@unit-db/volunteering_test",
                "E2E_DATABASE_URL": "postgresql+psycopg://test:test@e2e-db/volunteering_e2e_test",
            }
        )
