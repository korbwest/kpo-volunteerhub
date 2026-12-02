"""Run independent test groups and retain reports even when one group fails."""

import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def validate_environment(environment):
    database = environment.get("DATABASE_URL", "")
    test_database = environment.get("TEST_DATABASE_URL", "")
    e2e = environment.get("E2E_DATABASE_URL", "")
    if database != test_database:
        raise ValueError("Migration and unit-test databases must match")
    for url, name in [(database, "volunteering_test"), (e2e, "volunteering_e2e_test")]:
        parsed = urlsplit(url)
        if parsed.scheme != "postgresql+psycopg" or parsed.path != f"/{name}":
            raise ValueError("Use only the dedicated lab7 PostgreSQL databases")


def clear_previous_reports(root):
    reports = root / "reports"
    for side in ("backend", "frontend", "e2e"):
        (reports / side).mkdir(parents=True, exist_ok=True)
        for name in (
            "junit.xml",
            "coverage.json",
            "coverage-summary.json",
            "ruff.json",
            "eslint.json",
        ):
            (reports / side / name).unlink(missing_ok=True)
    generated = [
        "reports/backend/coverage.xml",
        "reports/test-results.html",
        "reports/metrics.json",
        "reports/run.json",
        "reports/e2e/html",
        "reports/e2e/artifacts",
        "frontend/reports/junit.xml",
        "frontend/coverage",
    ]
    for name in generated:
        path = root / name
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Generated report path escapes the test workspace")
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)


def main():
    validate_environment(os.environ)
    clear_previous_reports(ROOT)
    reports = ROOT / "reports"
    results = {}

    def run(name, args, folder="."):
        results[name] = subprocess.run(args, cwd=ROOT / folder, check=False).returncode

    npm = "npm.cmd" if os.name == "nt" else "npm"
    run(
        "report-tests",
        [sys.executable, "-m", "unittest", "discover", "-s", "scripts/tests", "-v"],
    )
    run(
        "backend-lint",
        [
            "ruff",
            "check",
            ".",
            "--output-format",
            "json",
            "--output-file",
            "../reports/backend/ruff.json",
        ],
        "backend",
    )
    run("backend-format", ["ruff", "format", "--check", "."], "backend")
    run("migrations", [sys.executable, "-m", "alembic", "upgrade", "head"], "backend")
    run("migration-models", [sys.executable, "-m", "alembic", "check"], "backend")
    run(
        "backend-tests",
        [
            sys.executable,
            "-m",
            "pytest",
            "--cov=app",
            "--cov-report=json:../reports/backend/coverage.json",
            "--cov-report=xml:../reports/backend/coverage.xml",
            "--junitxml=../reports/backend/junit.xml",
        ],
        "backend",
    )
    run(
        "frontend-lint",
        [
            npm,
            "run",
            "lint",
            "--",
            "--format",
            "json",
            "--output-file",
            "../reports/frontend/eslint.json",
        ],
        "frontend",
    )
    run("frontend-format", [npm, "run", "format:check"], "frontend")
    run("frontend-tests", [npm, "run", "test:coverage"], "frontend")
    for source, target in [
        ("reports/junit.xml", "junit.xml"),
        ("coverage/coverage-summary.json", "coverage-summary.json"),
        ("package-lock.json", "package-lock.json"),
    ]:
        path = ROOT / "frontend" / source
        if path.exists():
            shutil.copyfile(path, reports / "frontend" / target)
    run("browser-tests", [npm, "run", "test:e2e"], "frontend")
    run("build", [npm, "run", "build"], "frontend")
    run("html-report", [sys.executable, "scripts/html_report.py"])
    run(
        "metrics",
        [
            sys.executable,
            "scripts/metrics.py",
            "--stage",
            "lab7",
            "--commit",
            os.environ.get("LAB7_COMMIT", "unknown"),
            "--skip-history",
        ],
    )
    (reports / "run.json").write_text(
        json.dumps(
            {
                "finished_at": datetime.now(UTC).isoformat(),
                "commit": os.environ.get("LAB7_COMMIT", "unknown"),
                "platform": platform.platform(),
                "exit_codes": results,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    raise SystemExit(1 if any(results.values()) else 0)


if __name__ == "__main__":
    main()
