import pytest
from conftest import login, register
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_completion import approved
from test_organizer_applications import pending


@pytest.mark.parametrize("status", ["APPROVED", "REJECTED"])
def test_decision_creates_one_private_notification(client, status):
    app_id, project_id, _, headers = pending(client)
    path = f"/api/applications/{app_id}/decision"
    body = {"status": status, "comment": "Причина <script>"}
    assert client.post(path, json=body, headers=headers).status_code == 200
    assert client.post(path, json=body, headers=headers).status_code == 200
    assert client.get("/api/my/notifications").status_code == 403
    volunteer_headers = login(client)
    response = client.get("/api/my/notifications")
    assert response.status_code == 200, response.text
    listing = response.json()
    assert listing["total"] == listing["unread_count"] == 1
    item = listing["items"][0]
    assert item["project_id"] == project_id
    assert "Причина <script>" in item["body"]
    assert item["read_at"] is None
    assert set(item) == {"id", "title", "body", "project_id", "created_at", "read_at"}
    read_path = f"/api/notifications/{item['id']}/read"
    assert client.post(read_path, headers={"Origin": "http://testserver"}).status_code == 403
    read = client.post(read_path, headers=volunteer_headers)
    assert read.status_code == 200
    assert client.post(read_path, headers=volunteer_headers).json() == read.json()
    assert client.get("/api/my/notifications?unread_only=true").json()["total"] == 0
    assert client.get("/api/my/notifications").json()["unread_count"] == 0
    client.post(f"/api/applications/{app_id}/cancel", headers=volunteer_headers)
    assert client.get("/api/my/notifications").json()["total"] == 1
    register(client, email="stranger@example.com")
    stranger_headers = login(client, "stranger@example.com")
    assert client.get("/api/my/notifications").json()["total"] == 0
    assert client.post(read_path, headers=stranger_headers).status_code == 404
    client.cookies.clear()
    assert client.get("/api/my/notifications").status_code == 401


def test_completion_notification_and_pagination(client):
    app_id, _, _, headers = approved(client)
    body = {"rating": 9, "comment": "Спасибо"}
    path = f"/api/applications/{app_id}/complete"
    assert client.post(path, json=body, headers=headers).status_code == 200
    client.post(path, json=body, headers=headers)
    login(client)
    page = client.get("/api/my/notifications?page_size=1").json()
    assert page["total"] == page["unread_count"] == 2
    assert "9 / 10" in page["items"][0]["body"]
    assert "15" in page["items"][0]["body"]
    second = client.get("/api/my/notifications?page_size=1&page=2").json()
    assert second["items"][0]["id"] != page["items"][0]["id"]
    for query in ["page=0", "page_size=101"]:
        assert client.get(f"/api/my/notifications?{query}").status_code == 422


def test_notification_insert_failure_rolls_back_decision(client, monkeypatch):
    from app.models import Application, Notification

    app_id, _, _, headers = pending(client)
    original = Session.flush

    def fail_notification(self, *args, **kwargs):
        if any(isinstance(obj, Notification) for obj in self.new):
            raise RuntimeError("Storage unavailable")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", fail_notification)
    with pytest.raises(RuntimeError, match="Storage unavailable"):
        client.post(
            f"/api/applications/{app_id}/decision",
            json={"status": "APPROVED", "comment": "Да"},
            headers=headers,
        )
    with Session(client.app.state.engine) as db:
        assert db.get(Application, app_id).status == "PENDING"
        assert db.scalar(select(func.count()).select_from(Notification)) == 0
