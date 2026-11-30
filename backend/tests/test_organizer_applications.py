from datetime import UTC, datetime, timedelta

import pytest
from conftest import login, register
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_applications import seed_application, setup_projects

from app.models import Application, ApplicationEvent, Project, User


def pending(client):
    projects, volunteer_id, volunteer_headers = setup_projects(client)
    response = client.post(f"/api/projects/{projects[0]}/applications", headers=volunteer_headers)
    assert response.status_code == 201
    return response.json()["id"], projects[0], volunteer_id, login(client, "owner@example.com")


@pytest.mark.parametrize("decision", ["APPROVED", "REJECTED"])
def test_decision_comment_visible_to_volunteer_and_preserved_after_cancel(client, decision):
    application_id, _, _, headers = pending(client)
    body = {"status": decision, "comment": "  Ждём вас на проекте  "}
    path = f"/api/applications/{application_id}/decision"
    response = client.post(path, json=body, headers=headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == decision
    assert result["history"][-1]["comment"] == body["comment"].strip()
    assert result["history"][-1]["from_status"] == "PENDING"
    assert len(result["history"]) == 2
    assert client.post(path, json=body, headers=headers).json() == result
    changed = {**body, "comment": "Другой комментарий"}
    assert client.post(path, json=changed, headers=headers).status_code == 409
    volunteer_headers = login(client)
    listing = client.get("/api/my/applications").json()
    assert listing["active_count"] == (1 if decision == "APPROVED" else 0)
    assert listing["items"][0]["history"][-1]["comment"] == body["comment"].strip()
    cancelled = client.post(f"/api/applications/{application_id}/cancel", headers=volunteer_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["history"][-2]["comment"] == body["comment"].strip()


@pytest.mark.parametrize("status", ["APPROVED", "REJECTED", "CANCELLED", "COMPLETED"])
def test_only_pending_can_receive_a_new_decision(client, status):
    projects, volunteer_id, _ = setup_projects(client)
    application_id = seed_application(client, projects[0], volunteer_id, status)
    headers = login(client, "owner@example.com")
    for decision in ["APPROVED", "REJECTED"]:
        response = client.post(
            f"/api/applications/{application_id}/decision",
            json={"status": decision, "comment": "Причина"},
            headers=headers,
        )
        assert response.status_code == 409
    with Session(client.app.state.engine) as db:
        assert db.get(Application, application_id).status == status
        assert db.scalar(select(func.count()).select_from(ApplicationEvent)) == 0


@pytest.mark.parametrize("comment", ["", "   ", "x" * 2001, None])
def test_comment_validation(client, comment):
    application_id, _, _, headers = pending(client)
    response = client.post(
        f"/api/applications/{application_id}/decision",
        json={"status": "APPROVED", "comment": comment},
        headers=headers,
    )
    assert response.status_code == 422
    with Session(client.app.state.engine) as db:
        assert db.get(Application, application_id).status == "PENDING"


def test_invalid_decisions_csrf_and_roles(client):
    application_id, _, volunteer_id, headers = pending(client)
    path = f"/api/applications/{application_id}/decision"
    body = {"status": "APPROVED", "comment": "Причина"}
    assert client.post(path, json=body, headers={"Origin": "http://testserver"}).status_code == 403
    for status in ["COMPLETED", "CANCELLED", "PENDING"]:
        assert (
            client.post(path, json={**body, "status": status}, headers=headers).status_code == 422
        )
    assert client.post(path, json={"status": "APPROVED"}, headers=headers).status_code == 422
    volunteer_headers = login(client)
    assert client.post(path, json=body, headers=volunteer_headers).status_code == 403
    assert client.get("/api/organizer/applications").status_code == 403
    assert client.get(f"/api/volunteers/{volunteer_id}").status_code == 403
    client.cookies.clear()
    assert client.get("/api/organizer/applications").status_code == 401
    assert client.get(f"/api/volunteers/{volunteer_id}").status_code == 401
    assert client.post(path, json=body, headers=headers).status_code == 401


def test_other_organizer_cannot_read_profile_or_decide(client):
    application_id, project_id, volunteer_id, _ = pending(client)
    register(client, email="other-org@example.com", role="ORGANIZER")
    headers = login(client, "other-org@example.com")
    assert client.get("/api/organizer/applications").json()["total"] == 0
    assert (
        client.get("/api/organizer/applications", params={"project_id": project_id}).status_code
        == 404
    )
    assert client.get(f"/api/volunteers/{volunteer_id}").status_code == 404
    assert (
        client.post(
            f"/api/applications/{application_id}/decision",
            json={"status": "REJECTED", "comment": "Причина"},
            headers=headers,
        ).status_code
        == 404
    )


def test_profile_exposes_only_public_fields_for_own_applicant(client):
    _, _, volunteer_id, _ = pending(client)
    with Session(client.app.state.engine) as db:
        volunteer = db.get(User, volunteer_id)
        volunteer.city, volunteer.description = "Ульяновск", "О себе"
        volunteer.skills, volunteer.interests = "Первая помощь", "Экология"
        db.commit()
    response = client.get(f"/api/volunteers/{volunteer_id}")
    assert response.status_code == 200
    assert set(response.json()) == {
        "id",
        "name",
        "avatar_url",
        "city",
        "description",
        "skills",
        "interests",
    }
    assert response.json()["skills"] == "Первая помощь"
    stranger = register(client, email="stranger@example.com").json()["id"]
    assert client.get(f"/api/volunteers/{stranger}").status_code == 404
    assert client.get("/api/volunteers/999999").status_code == 404


def test_listing_filters_search_and_pagination(client):
    projects, volunteer_id, _ = setup_projects(client, 3)
    for project_id, status in zip(projects, ["PENDING", "REJECTED", "CANCELLED"], strict=True):
        seed_application(client, project_id, volunteer_id, status)
    login(client, "owner@example.com")
    first = client.get("/api/organizer/applications", params={"page_size": 1}).json()
    second = client.get("/api/organizer/applications", params={"page_size": 1, "page": 2}).json()
    assert first["total"] == 3
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert first["items"][0]["volunteer"]["id"] == volunteer_id
    assert "email" not in str(first)
    for search in ["АННА", "ПРИЮТ"]:
        assert (
            client.get("/api/organizer/applications", params={"search": search}).json()["total"]
            == 3
        )
    assert client.get("/api/organizer/applications", params={"search": "%"}).json()["total"] == 0
    assert (
        client.get("/api/organizer/applications", params={"status": "REJECTED"}).json()["total"]
        == 1
    )
    assert (
        client.get("/api/organizer/applications", params={"project_id": projects[0]}).json()[
            "total"
        ]
        == 1
    )
    for params in [{"page": 0}, {"page_size": 101}, {"status": "INVALID"}]:
        assert client.get("/api/organizer/applications", params=params).status_code == 422


@pytest.mark.parametrize("project_status", ["DRAFT", "ARCHIVED"])
def test_cannot_decide_on_unpublished_project(client, project_status):
    application_id, project_id, _, headers = pending(client)
    with Session(client.app.state.engine) as db:
        db.get(Project, project_id).status = project_status
        db.commit()
    assert (
        client.post(
            f"/api/applications/{application_id}/decision",
            json={"status": "APPROVED", "comment": "Причина"},
            headers=headers,
        ).status_code
        == 409
    )
    assert client.get("/api/organizer/applications").json()["total"] == 1


def test_existing_application_can_be_approved_after_project_start(client):
    application_id, project_id, _, headers = pending(client)
    with Session(client.app.state.engine) as db:
        db.get(Project, project_id).starts_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()
    response = client.post(
        f"/api/applications/{application_id}/decision",
        json={"status": "APPROVED", "comment": "Присоединяйтесь к команде"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"


def test_rejection_frees_slot_without_allowing_resubmission(client):
    projects, volunteer_id, headers = setup_projects(client, 11)
    applications = [
        seed_application(client, project_id, volunteer_id, "PENDING")
        for project_id in projects[:10]
    ]
    next_project = f"/api/projects/{projects[10]}/applications"
    assert client.post(next_project, headers=headers).status_code == 409
    owner_headers = login(client, "owner@example.com")
    assert (
        client.post(
            f"/api/applications/{applications[0]}/decision",
            json={"status": "REJECTED", "comment": "Команда набрана"},
            headers=owner_headers,
        ).status_code
        == 200
    )
    headers = login(client)
    assert client.get("/api/my/applications").json()["active_count"] == 9
    assert (
        client.post(f"/api/projects/{projects[0]}/applications", headers=headers).status_code == 409
    )
    assert client.post(next_project, headers=headers).status_code == 201
    assert client.get("/api/my/applications").json()["active_count"] == 10
