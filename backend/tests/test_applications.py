from datetime import UTC, datetime, timedelta

import pytest
from conftest import login, register
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_projects import payload

from app.models import Application, Project


def setup_projects(client, count=1):
    owner_id = register(client, email="owner@example.com", role="ORGANIZER").json()["id"]
    volunteer_id = register(client).json()["id"]
    with Session(client.app.state.engine) as db:
        projects = [
            Project(
                **payload(starts_at=datetime.now(UTC) + timedelta(days=2)),
                owner_id=owner_id,
                status="PUBLISHED",
            )
            for _ in range(count)
        ]
        db.add_all(projects)
        db.commit()
        ids = [project.id for project in projects]
    return ids, volunteer_id, login(client)


def seed_application(client, project_id, volunteer_id, status):
    with Session(client.app.state.engine) as db:
        application = Application(project_id=project_id, volunteer_id=volunteer_id, status=status)
        db.add(application)
        db.commit()
        return application.id


def test_submit_list_and_cancel(client):
    projects, _, headers = setup_projects(client)
    path = f"/api/projects/{projects[0]}/applications"
    response = client.post(path, headers=headers)
    assert response.status_code == 201, response.text
    application = response.json()
    assert application["status"] == "PENDING"
    assert application["project"]["id"] == projects[0]
    assert application["history"][0]["from_status"] is None
    assert application["history"][0]["to_status"] == "PENDING"
    listing = client.get("/api/my/applications").json()
    assert listing["total"] == listing["active_count"] == 1
    assert listing["limit"] == 10
    assert listing["items"][0]["id"] == application["id"]
    response = client.post(f"/api/applications/{application['id']}/cancel", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"
    assert [event["to_status"] for event in response.json()["history"]] == ["PENDING", "CANCELLED"]
    assert client.get("/api/my/applications").json()["active_count"] == 0
    assert client.post(path, headers=headers).status_code == 409


@pytest.mark.parametrize("status", ["PENDING", "APPROVED", "REJECTED", "CANCELLED", "COMPLETED"])
def test_duplicate_application_forbidden_in_every_status(client, status):
    projects, volunteer_id, headers = setup_projects(client)
    seed_application(client, projects[0], volunteer_id, status)
    assert (
        client.post(f"/api/projects/{projects[0]}/applications", headers=headers).status_code == 409
    )
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(Application)) == 1


def test_limit_counts_only_active_and_cancel_frees_slot(client):
    projects, volunteer_id, headers = setup_projects(client, 15)
    for index in range(9):
        seed_application(
            client, projects[index], volunteer_id, "PENDING" if index % 2 else "APPROVED"
        )
    for index, status in enumerate(["REJECTED", "CANCELLED", "COMPLETED"], start=9):
        seed_application(client, projects[index], volunteer_id, status)
    tenth = client.post(f"/api/projects/{projects[12]}/applications", headers=headers)
    assert tenth.status_code == 201
    assert (
        client.post(f"/api/projects/{projects[13]}/applications", headers=headers).status_code
        == 409
    )
    filtered = client.get("/api/my/applications", params={"project_id": projects[14]}).json()
    assert filtered["items"] == []
    assert filtered["active_count"] == 10
    client.post(f"/api/applications/{tenth.json()['id']}/cancel", headers=headers)
    assert (
        client.post(f"/api/projects/{projects[13]}/applications", headers=headers).status_code
        == 201
    )


@pytest.mark.parametrize("status", ["DRAFT", "ARCHIVED"])
def test_cannot_apply_to_hidden_project(client, status):
    projects, _, headers = setup_projects(client)
    with Session(client.app.state.engine) as db:
        db.get(Project, projects[0]).status = status
        db.commit()
    assert (
        client.post(f"/api/projects/{projects[0]}/applications", headers=headers).status_code == 404
    )


def test_cannot_apply_after_start(client):
    projects, _, headers = setup_projects(client)
    with Session(client.app.state.engine) as db:
        db.get(Project, projects[0]).starts_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    assert (
        client.post(f"/api/projects/{projects[0]}/applications", headers=headers).status_code == 409
    )


@pytest.mark.parametrize(
    "status,started,delta",
    [
        ("PENDING", False, 0),
        ("PENDING", True, 0),
        ("APPROVED", False, -1),
        ("APPROVED", True, -5),
        ("REJECTED", True, 0),
        ("COMPLETED", True, 0),
    ],
)
def test_cancellation_records_penalty_once(client, status, started, delta):
    projects, volunteer_id, headers = setup_projects(client)
    application_id = seed_application(client, projects[0], volunteer_id, status)
    if started:
        with Session(client.app.state.engine) as db:
            db.get(Project, projects[0]).starts_at = datetime.now(UTC) - timedelta(hours=1)
            if status in {"REJECTED", "COMPLETED"}:
                db.get(Project, projects[0]).status = "ARCHIVED"
            db.commit()
    path = f"/api/applications/{application_id}/cancel"
    response = client.post(path, headers=headers)
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "CANCELLED"
    assert result["history"][-1]["from_status"] == status
    assert result["history"][-1]["points_delta"] == delta
    assert result["history"][-1]["created_at"].endswith("+00:00")
    assert client.post(path, headers=headers).json() == result


def test_access_csrf_and_ownership(client):
    projects, volunteer_id, headers = setup_projects(client)
    application_id = seed_application(client, projects[0], volunteer_id, "PENDING")
    submit = f"/api/projects/{projects[0]}/applications"
    cancel = f"/api/applications/{application_id}/cancel"
    for path in (submit, cancel):
        assert client.post(path, headers={"Origin": "http://testserver"}).status_code == 403
    register(client, email="other@example.com")
    other_headers = login(client, "other@example.com")
    assert client.get("/api/my/applications").json()["total"] == 0
    assert client.post(cancel, headers=other_headers).status_code == 404
    assert client.post("/api/applications/999999/cancel", headers=other_headers).status_code == 404
    assert (
        client.post("/api/projects/999999/applications", headers=other_headers).status_code == 404
    )
    owner_headers = login(client, "owner@example.com")
    assert client.get("/api/my/applications").status_code == 403
    for path in (submit, cancel):
        assert client.post(path, headers=owner_headers).status_code == 403
    client.cookies.clear()
    assert client.get("/api/my/applications").status_code == 401
    for path in (submit, cancel):
        assert client.post(path, headers=headers).status_code == 401


def test_listing_filters_pagination_and_history_is_private(client):
    projects, volunteer_id, _ = setup_projects(client, 3)
    for project_id, status in zip(projects, ["PENDING", "APPROVED", "CANCELLED"], strict=True):
        seed_application(client, project_id, volunteer_id, status)
    first = client.get("/api/my/applications", params={"page_size": 1}).json()
    second = client.get("/api/my/applications", params={"page_size": 1, "page": 2}).json()
    assert first["total"] == 3
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert first["active_count"] == 2
    filtered = client.get("/api/my/applications", params={"status": "CANCELLED"}).json()
    assert filtered["total"] == 1
    assert filtered["active_count"] == 2
    for params in ({"page": 0}, {"page_size": 101}, {"status": "UNKNOWN"}):
        assert client.get("/api/my/applications", params=params).status_code == 422
    assert "history" not in client.get(f"/api/projects/{projects[0]}").json()
