from conftest import login, register
from sqlalchemy.orm import Session
from test_applications import seed_application, setup_projects

from app.models import Project


def test_dashboard_roles_and_empty_account(client):
    assert client.get("/api/organizer/dashboard").status_code == 401
    register(client)
    login(client)
    assert client.get("/api/organizer/dashboard").status_code == 403
    register(client, email="owner@example.com", role="ORGANIZER")
    login(client, "owner@example.com")
    response = client.get("/api/organizer/dashboard")
    assert response.status_code == 200
    assert response.json() == {
        "project_count": 0,
        "projects_by_status": {"DRAFT": 0, "PUBLISHED": 0, "ARCHIVED": 0},
        "participant_count": 0,
        "pending_count": 0,
        "completed_count": 0,
        "recent_projects": [],
    }


def test_dashboard_counts_unique_participants_and_own_projects(client):
    projects, volunteer_id, _ = setup_projects(client, 7)
    second = register(client, email="second@example.com").json()["id"]
    for project, status in zip(
        projects[:5], ["APPROVED", "COMPLETED", "PENDING", "CANCELLED", "REJECTED"], strict=True
    ):
        seed_application(client, project, volunteer_id, status)
    seed_application(client, projects[0], second, "COMPLETED")
    with Session(client.app.state.engine) as db:
        db.get(Project, projects[1]).status = "ARCHIVED"
        db.get(Project, projects[-1]).status = "DRAFT"
        db.commit()
    login(client, "owner@example.com")
    data = client.get("/api/organizer/dashboard").json()
    assert data["project_count"] == 7
    assert data["projects_by_status"] == {"DRAFT": 1, "PUBLISHED": 5, "ARCHIVED": 1}
    assert data["participant_count"] == data["completed_count"] == 2
    assert data["pending_count"] == 1
    assert [row["id"] for row in data["recent_projects"]] == list(reversed(projects))[:5]
    assert data["recent_projects"][-1]["pending_count"] == 1
    assert "email" not in str(data)
    register(client, email="other@example.com", role="ORGANIZER")
    login(client, "other@example.com")
    assert client.get("/api/organizer/dashboard").json()["project_count"] == 0
    assert client.get("/api/organizer/dashboard").json()["participant_count"] == 0


def test_recent_project_counts_exclude_cancelled_and_pending_participants(client):
    projects, volunteer_id, headers = setup_projects(client)
    seed_application(client, projects[0], volunteer_id, "APPROVED")
    login(client, "owner@example.com")
    row = client.get("/api/organizer/dashboard").json()["recent_projects"][0]
    assert row["participant_count"] == 1
    assert row["pending_count"] == 0
    headers = login(client)
    app_id = client.get("/api/my/applications").json()["items"][0]["id"]
    client.post(f"/api/applications/{app_id}/cancel", headers=headers)
    login(client, "owner@example.com")
    data = client.get("/api/organizer/dashboard").json()
    assert data["participant_count"] == 0
    assert data["recent_projects"][0]["participant_count"] == 0
