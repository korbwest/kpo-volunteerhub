"""Disposable browser-test API. Never imported by the production application."""

import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import uvicorn
from fastapi import Header, HTTPException
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.mail_worker import MailSettings, deliver_one
from app.main import create_app
from app.models import Project

ORIGIN = "http://127.0.0.1:5180"
TOKEN = "local-browser-test-fixtures"


def validate_database_url(url):
    parsed = make_url(url)
    if parsed.get_backend_name() != "postgresql" or parsed.database != "volunteering_e2e_test":
        raise ValueError("E2E_DATABASE_URL must point to PostgreSQL volunteering_e2e_test")


def build_app(engine):
    app = create_app(engine, secret="browser-test-secret-never-used-in-production", origin=ORIGIN)
    app.state.secure_cookie = False

    @app.post("/api/__test__/deliver")
    def deliver(x_test_token: str = Header(default="")):
        if x_test_token != TOKEN:
            raise HTTPException(403)
        host = os.environ.get("E2E_SMTP_HOST", "127.0.0.1")
        if host not in {"127.0.0.1", "mailpit"}:
            raise HTTPException(400, "Only the test SMTP receiver is allowed")
        config = MailSettings(host, 1025, "none", "", "", "test@example.com", ORIGIN)
        count = 0
        while count < 100 and deliver_one(engine, config):
            count += 1
        return {"processed": count}

    @app.post("/api/__test__/projects/{project_id}/start")
    def start_project(project_id: int, x_test_token: str = Header(default="")):
        if x_test_token != TOKEN:
            raise HTTPException(403)
        with Session(engine) as db:
            project = db.get(Project, project_id)
            if project is None:
                raise HTTPException(404)
            project.starts_at = datetime.now(UTC) - timedelta(hours=1)
            db.commit()
        return {"started": True}

    return app


def main():
    with tempfile.TemporaryDirectory(prefix="volunteerhub-e2e-") as temporary:
        url = os.environ.get("E2E_DATABASE_URL")
        if url:
            validate_database_url(url)
        elif os.environ.get("E2E_SQLITE") == "1":
            url = "sqlite:///" + (Path(temporary) / "browser-test.db").as_posix()
        else:
            raise ValueError("Set E2E_DATABASE_URL or explicitly use E2E_SQLITE=1 for smoke tests")
        engine = create_engine(url)
        if engine.dialect.name == "sqlite":

            @event.listens_for(engine, "connect")
            def sqlite_settings(connection, _record):
                connection.execute("PRAGMA foreign_keys=ON")
                connection.create_function(
                    "lower", 1, lambda value: value.lower() if value is not None else None
                )

        try:
            if inspect(engine).get_table_names():
                raise RuntimeError(
                    "E2E database must be empty; the stand never clears existing data"
                )
            subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                check=True,
                cwd=Path(__file__).parent,
                env={**os.environ, "DATABASE_URL": url},
            )
            uvicorn.run(build_app(engine), host="127.0.0.1", port=8091)
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
