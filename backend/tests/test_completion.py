from datetime import UTC, datetime, timedelta

import pytest
from conftest import login, register
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_organizer_applications import pending

from app.models import Application, ApplicationEvent, Project


def approved(client, category="ANIMALS", started=True):
    application_id, project_id, volunteer_id, headers = pending(client)
    response = client.post(
        f"/api/applications/{application_id}/decision",
        json={"status": "APPROVED", "comment": "Добро пожаловать"},
        headers=headers,
    )
    assert response.status_code == 200
    with Session(client.app.state.engine) as db:
        project = db.get(Project, project_id)
        project.category = category
        if started:
            project.starts_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()
    return application_id, project_id, volunteer_id, headers


@pytest.mark.parametrize(
    "category,points",
    [
        ("ANIMALS", 15),
        ("ECOLOGY", 10),
        ("SOCIAL", 20),
        ("CULTURE", 10),
        ("EDUCATION", 25),
    ],
)
def test_complete_awards_once_and_cancel_reverses_original_reward(client, category, points):
    app_id, project_id, _, headers = approved(client, category)
    path = f"/api/applications/{app_id}/complete"
    body = {"rating": 8, "comment": "  Спасибо!  "}
    response = client.post(path, json=body, headers=headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "COMPLETED"
    assert result["history"][-1]["rating"] == 8
    assert result["history"][-1]["points_delta"] == points
    assert result["history"][-1]["comment"] == "Спасибо!"
    assert client.post(path, json=body, headers=headers).json() == result
    assert client.post(path, json={"rating": 9}, headers=headers).status_code == 409
    volunteer_headers = login(client)
    stats = client.get("/api/my/statistics").json()
    assert stats == {
        "points": points,
        "completed_count": 1,
        "average_rating": 8,
        "rank": 1,
        "rated_volunteers": 1,
        "grade": 2,
        "grade_name": "Проросток",
    }
    with Session(client.app.state.engine) as db:
        project = db.get(Project, project_id)
        project.category, project.status = "CULTURE", "ARCHIVED"
        db.commit()
    cancelled = client.post(f"/api/applications/{app_id}/cancel", headers=volunteer_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["history"][-1]["points_delta"] == -points
    assert cancelled.json()["history"][-2]["rating"] == 8
    assert (
        client.post(f"/api/applications/{app_id}/cancel", headers=volunteer_headers).json()
        == cancelled.json()
    )
    stats = client.get("/api/my/statistics").json()
    assert stats["points"] == stats["completed_count"] == 0
    assert stats["average_rating"] is stats["rank"] is None
    assert stats["grade"] == 1
    owner_headers = login(client, "owner@example.com")
    assert client.post(path, json=body, headers=owner_headers).status_code == 409


@pytest.mark.parametrize("rating", [0, 11, -1, 8.5, "8", True, None])
def test_completion_requires_integer_rating(client, rating):
    app_id, _, _, headers = approved(client)
    assert (
        client.post(
            f"/api/applications/{app_id}/complete", json={"rating": rating}, headers=headers
        ).status_code
        == 422
    )
    with Session(client.app.state.engine) as db:
        assert db.get(Application, app_id).status == "APPROVED"


def test_completion_permissions_and_start_time(client):
    app_id, _, _, headers = approved(client, started=False)
    path, body = f"/api/applications/{app_id}/complete", {"rating": 10}
    assert client.post(path, json=body, headers=headers).status_code == 409
    assert client.post(path, json={}, headers=headers).status_code == 422
    assert (
        client.post(path, json={**body, "comment": "x" * 2001}, headers=headers).status_code == 422
    )
    assert client.post(path, json=body, headers={"Origin": "http://testserver"}).status_code == 403
    assert client.get("/api/my/statistics").status_code == 403
    register(client, email="other@example.com", role="ORGANIZER")
    other_headers = login(client, "other@example.com")
    assert client.post(path, json=body, headers=other_headers).status_code == 404
    volunteer_headers = login(client)
    assert client.post(path, json=body, headers=volunteer_headers).status_code == 403
    client.cookies.clear()
    assert client.get("/api/my/statistics").status_code == 401
    assert client.post(path, json=body, headers=headers).status_code == 401


@pytest.mark.parametrize("status", ["PENDING", "REJECTED", "CANCELLED", "COMPLETED"])
def test_completion_rejects_other_statuses(client, status):
    app_id, _, _, headers = approved(client)
    with Session(client.app.state.engine) as db:
        db.get(Application, app_id).status = status
        db.commit()
    assert (
        client.post(
            f"/api/applications/{app_id}/complete", json={"rating": 7}, headers=headers
        ).status_code
        == 409
    )


def test_old_penalties_and_unrated_completions_remain_valid(client):
    app_id, _, _, _ = approved(client)
    headers = login(client)
    assert client.post(f"/api/applications/{app_id}/cancel", headers=headers).status_code == 200
    assert client.get("/api/my/statistics").json()["points"] == -5
    with Session(client.app.state.engine) as db:
        db.get(Application, app_id).status = "COMPLETED"
        db.commit()
    stats = client.get("/api/my/statistics").json()
    assert stats["completed_count"] == 1
    assert stats["average_rating"] is None
    client.post(f"/api/applications/{app_id}/cancel", headers=headers)
    assert client.get("/api/my/statistics").json()["points"] == -5
    with Session(client.app.state.engine) as db:
        assert (
            list(db.scalars(select(ApplicationEvent).order_by(ApplicationEvent.id)))[
                -1
            ].points_delta
            == 0
        )
