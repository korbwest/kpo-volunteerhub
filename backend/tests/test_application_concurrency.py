from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_applications import seed_application, setup_projects

from app.application_services import cancellation_delta
from app.models import Application, ApplicationEvent, Project, User


def test_penalty_changes_at_exact_start():
    starts = datetime(2027, 1, 1, tzinfo=UTC)
    assert cancellation_delta("APPROVED", starts, starts - timedelta(microseconds=1)) == -1
    assert cancellation_delta("APPROVED", starts, starts) == -5
    assert cancellation_delta("APPROVED", starts.replace(tzinfo=None), starts) == -5
    assert cancellation_delta("COMPLETED", starts, starts + timedelta(days=1)) == 0


@pytest.mark.parametrize("same_project", [False, True])
def test_concurrent_submissions_cannot_exceed_limit_or_duplicate(client, same_project):
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Concurrent applications require PostgreSQL row locks")
    projects, volunteer_id, headers = setup_projects(client, 11)
    for project_id in projects[:9]:
        seed_application(client, project_id, volunteer_id, "PENDING")
    with Session(engine) as db, ThreadPoolExecutor(max_workers=2) as executor:
        db.scalar(select(User).where(User.id == volunteer_id).with_for_update())
        targets = [projects[9], projects[9] if same_project else projects[10]]
        futures = [
            executor.submit(client.post, f"/api/projects/{target}/applications", headers=headers)
            for target in targets
        ]
        try:
            for future in futures:
                with pytest.raises(TimeoutError):
                    future.result(timeout=0.5)
        finally:
            db.commit()
        assert sorted(future.result(timeout=15).status_code for future in futures) == [201, 409]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Application)) == 10
        assert db.scalar(select(func.count()).select_from(ApplicationEvent)) == 1


def test_submit_rechecks_project_after_concurrent_archive(client):
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Concurrent project transitions require PostgreSQL row locks")
    projects, _, headers = setup_projects(client)
    with Session(engine) as db, ThreadPoolExecutor(max_workers=1) as executor:
        project = db.scalar(select(Project).where(Project.id == projects[0]).with_for_update())
        future = executor.submit(
            client.post, f"/api/projects/{project.id}/applications", headers=headers
        )
        try:
            with pytest.raises(TimeoutError):
                future.result(timeout=0.5)
        finally:
            project.status = "ARCHIVED"
            db.commit()
        assert future.result(timeout=15).status_code == 404
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Application)) == 0


def test_concurrent_cancellation_records_one_penalty(client):
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Concurrent cancellations require PostgreSQL row locks")
    projects, volunteer_id, headers = setup_projects(client)
    application_id = seed_application(client, projects[0], volunteer_id, "APPROVED")
    with Session(engine) as db, ThreadPoolExecutor(max_workers=2) as executor:
        db.scalar(select(User).where(User.id == volunteer_id).with_for_update())
        futures = [
            executor.submit(
                client.post, f"/api/applications/{application_id}/cancel", headers=headers
            )
            for _ in range(2)
        ]
        try:
            for future in futures:
                with pytest.raises(TimeoutError):
                    future.result(timeout=0.5)
        finally:
            db.commit()
        assert [future.result(timeout=15).status_code for future in futures] == [200, 200]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ApplicationEvent)) == 1
        assert db.scalar(select(ApplicationEvent)).points_delta == -1
