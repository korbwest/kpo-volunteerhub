import pytest
from conftest import login, register
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_projects import payload

from app import models

STATUSES = ["PENDING", "APPROVED", "REJECTED", "CANCELLED", "COMPLETED"]


def with_application(client, status, project_status="PUBLISHED"):
    register(client, role="ORGANIZER")
    headers = login(client)
    project_id = client.post("/api/projects", json=payload(), headers=headers).json()["id"]
    volunteer_id = register(client, email="participant@example.com").json()["id"]
    with Session(client.app.state.engine) as db:
        project = db.get(models.Project, project_id)
        project.status = project_status
        application = models.Application(
            project_id=project_id, volunteer_id=volunteer_id, status=status
        )
        db.add(application)
        db.commit()
    return project_id, volunteer_id, headers


@pytest.mark.parametrize("status", STATUSES)
@pytest.mark.parametrize("project_status", ["DRAFT", "PUBLISHED", "ARCHIVED"])
def test_any_application_prevents_project_deletion(client, status, project_status):
    project_id, _, headers = with_application(client, status, project_status)
    assert client.delete(f"/api/projects/{project_id}", headers=headers).status_code == 409
    with Session(client.app.state.engine) as db:
        assert db.get(models.Project, project_id) is not None
        assert db.scalar(select(models.Application)).status == status


@pytest.mark.parametrize("status", STATUSES)
def test_any_application_prevents_return_to_draft(client, status):
    project_id, _, headers = with_application(client, status)
    response = client.post(
        f"/api/projects/{project_id}/status", json={"status": "DRAFT"}, headers=headers
    )
    assert response.status_code == 409
    assert client.get(f"/api/projects/{project_id}").json()["status"] == "PUBLISHED"


@pytest.mark.parametrize("status", STATUSES)
def test_archive_requires_no_active_applications(client, status):
    project_id, _, headers = with_application(client, status)
    response = client.post(
        f"/api/projects/{project_id}/status", json={"status": "ARCHIVED"}, headers=headers
    )
    active = status in {"PENDING", "APPROVED"}
    assert response.status_code == (409 if active else 200)
    assert client.get(f"/api/projects/{project_id}").json()["status"] == (
        "PUBLISHED" if active else "ARCHIVED"
    )


@pytest.mark.parametrize("status", STATUSES)
def test_archive_visible_only_to_owner_and_applicant(client, status):
    project_id, _, headers = with_application(client, status, "ARCHIVED")
    path = f"/api/projects/{project_id}"
    assert client.get(path).status_code == 200
    headers = login(client, "participant@example.com")
    assert client.get(path).status_code == 200
    assert client.get("/api/projects").json()["total"] == 0
    assert client.patch(path, json=payload(), headers=headers).status_code == 403
    client.cookies.clear()
    assert client.get(path).status_code == 404
    register(client, email="outsider@example.com")
    login(client, "outsider@example.com")
    assert client.get(path).status_code == 404
    register(client, email="other-org@example.com", role="ORGANIZER")
    login(client, "other-org@example.com")
    assert client.get(path).status_code == 404


def test_application_does_not_expose_draft(client):
    project_id, _, _ = with_application(client, "CANCELLED", "DRAFT")
    login(client, "participant@example.com")
    assert client.get(f"/api/projects/{project_id}").status_code == 404


@pytest.mark.parametrize("status", STATUSES)
def test_application_prevents_profile_deletion(client, status):
    _, volunteer_id, _ = with_application(client, status, "ARCHIVED")
    headers = login(client, "participant@example.com")
    assert client.delete("/api/profile", headers=headers).status_code == 409
    assert client.get("/api/profile").status_code == 200
    with Session(client.app.state.engine) as db:
        assert db.get(models.User, volunteer_id) is not None
        assert db.scalar(select(models.Application)).status == status
