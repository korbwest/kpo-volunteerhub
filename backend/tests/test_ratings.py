import pytest
from conftest import login, register
from sqlalchemy.orm import Session
from test_applications import seed_application, setup_projects

from app.models import ApplicationEvent
from app.rating_services import grade_for, volunteer_statistics


@pytest.mark.parametrize(
    "count,mean,expected",
    [
        (0, None, 1),
        (1, 10, 2),
        (3, 10, 2),
        (4, 8, 3),
        (6, 8, 3),
        (7, 10, 4),
        (15, 10, 4),
        (16, 7, 4),
        (16, 7.01, 5),
        (16, None, 4),
    ],
)
def test_grade_boundaries(count, mean, expected):
    assert grade_for(count, mean) == expected


def test_ranking_ties_and_cancel_update_other_volunteers(client):
    projects, first, headers = setup_projects(client, 2)
    second = register(client, email="second@example.com").json()["id"]
    third = register(client, email="third@example.com").json()["id"]
    # The first volunteer averages 8, tied with the second; third averages 7.
    ids = []
    for user_id, project_id, rating in [
        (first, projects[0], 10),
        (first, projects[1], 6),
        (second, projects[0], 8),
        (third, projects[0], 7),
    ]:
        app_id = seed_application(client, project_id, user_id, "COMPLETED")
        ids.append(app_id)
        with Session(client.app.state.engine) as db:
            db.add(
                ApplicationEvent(
                    application_id=app_id,
                    from_status="APPROVED",
                    to_status="COMPLETED",
                    rating=rating,
                    points_delta=15,
                )
            )
            db.commit()
    with Session(client.app.state.engine) as db:
        assert volunteer_statistics(db, first)["rank"] == 1
        assert volunteer_statistics(db, second)["rank"] == 1
        assert volunteer_statistics(db, third)["rank"] == 3
    assert client.post(f"/api/applications/{ids[0]}/cancel", headers=headers).status_code == 200
    with Session(client.app.state.engine) as db:
        assert volunteer_statistics(db, first)["rank"] == 3
        assert volunteer_statistics(db, second)["rank"] == 1
        assert volunteer_statistics(db, third)["rank"] == 2
    login(client, "third@example.com")
    stats = client.get("/api/my/statistics").json()
    assert stats["rated_volunteers"] == 3
    assert stats["average_rating"] == 7


def test_new_volunteer_statistics(client):
    register(client)
    login(client)
    assert client.get("/api/my/statistics").json() == {
        "points": 0,
        "completed_count": 0,
        "average_rating": None,
        "rank": None,
        "rated_volunteers": 0,
        "grade": 1,
        "grade_name": "Семечко",
    }
