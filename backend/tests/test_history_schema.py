from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, delete, event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_projects import payload

from app.db import Base
from app.models import Application, ApplicationEvent, Notification, Project, User


def test_history_migration_preserves_data_and_enforces_constraints(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    command.upgrade(config, "0001")
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    with Session(engine) as db:
        owner = User(email="owner@example.com", password_hash="unused", role="ORGANIZER", name="O")
        volunteer = User(email="v@example.com", password_hash="unused", role="VOLUNTEER", name="V")
        db.add_all([owner, volunteer])
        db.flush()
        project = Project(**payload(starts_at=datetime(2027, 1, 1, tzinfo=UTC)), owner_id=owner.id)
        db.add(project)
        db.commit()
        project_id, volunteer_id = project.id, volunteer.id

    command.upgrade(config, "0002")
    with Session(engine) as db:
        db.add(Application(project_id=project_id, volunteer_id=volunteer_id, status="APPROVED"))
        db.commit()
    command.upgrade(config, "0003")
    with engine.connect() as connection:
        previous_event_id = connection.scalar(text("SELECT id FROM application_events"))
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    with Session(engine) as db:
        assert db.get(Project, project_id).title == payload()["title"]
        application = db.scalar(select(Application))
        assert application.created_at is not None
        initial_event = db.scalar(select(ApplicationEvent))
        assert initial_event.id == previous_event_id
        assert initial_event.comment == ""
        assert initial_event.rating is None
        assert initial_event.application_id == application.id
        assert initial_event.from_status is None
        assert initial_event.to_status == "APPROVED"
        assert initial_event.points_delta == 0
        assert initial_event.created_at == application.created_at
        initial_event.comment = "Существующая история сохранена"
        initial_event.rating = 9
        db.add(
            Notification(
                event_id=initial_event.id,
                user_id=volunteer_id,
                project_id=project_id,
                title="Сохранённое уведомление",
                body="Решение",
                email="v@example.com",
            )
        )
        db.commit()
        assert db.scalar(select(Notification)).sent_at is None
        initial_event.rating = 11
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        for statement in (
            delete(Project).where(Project.id == project_id),
            delete(User).where(User.id == volunteer_id),
        ):
            with pytest.raises(IntegrityError):
                db.execute(statement)
                db.commit()
            db.rollback()
        for values in (
            {"project_id": project_id, "volunteer_id": volunteer_id},
            {"project_id": project_id + 100, "volunteer_id": volunteer_id},
            {"project_id": project_id, "volunteer_id": volunteer_id + 100},
        ):
            db.add(Application(**values))
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
        application = db.scalar(select(Application))
        application.status = "UNKNOWN"
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    command.downgrade(config, "0004")
    with engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT comment FROM application_events"))
            == "Существующая история сохранена"
        )
    command.upgrade(config, "head")
    with Session(engine) as db:
        assert db.scalar(select(ApplicationEvent)).rating is None
    command.downgrade(config, "0003")
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT to_status FROM application_events")) == "APPROVED"
        assert connection.scalar(text("SELECT id FROM application_events")) == previous_event_id
    command.upgrade(config, "head")
    command.downgrade(config, "0002")
    with Session(engine) as db:
        assert db.scalar(select(Application)).status == "APPROVED"
    command.downgrade(config, "0001")
    with Session(engine) as db:
        assert db.get(Project, project_id).title == payload()["title"]
        assert db.get(User, volunteer_id).name == "V"
    command.upgrade(config, "head")
    engine.dispose()
