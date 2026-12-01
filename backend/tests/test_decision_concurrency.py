from concurrent.futures import ThreadPoolExecutor, TimeoutError

import pytest
from conftest import login
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_organizer_applications import pending

from app.models import Application, ApplicationEvent, User


@pytest.mark.parametrize("same_decision", [False, True])
def test_concurrent_decisions_create_one_event(client, same_decision):
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Concurrent decisions require PostgreSQL row locks")
    application_id, _, volunteer_id, headers = pending(client)
    statuses = ["APPROVED", "APPROVED" if same_decision else "REJECTED"]
    with Session(engine) as db, ThreadPoolExecutor(max_workers=2) as executor:
        db.scalar(select(User).where(User.id == volunteer_id).with_for_update())
        futures = [
            executor.submit(
                client.post,
                f"/api/applications/{application_id}/decision",
                json={"status": status, "comment": "Решение"},
                headers=headers,
            )
            for status in statuses
        ]
        try:
            for future in futures:
                with pytest.raises(TimeoutError):
                    future.result(timeout=0.5)
        finally:
            db.commit()
        assert sorted(future.result(timeout=15).status_code for future in futures) == (
            [200, 200] if same_decision else [200, 409]
        )
    with Session(engine) as db:
        history = list(db.scalars(select(ApplicationEvent).order_by(ApplicationEvent.id)))
        assert len(history) == 2
        assert history[-1].to_status == db.get(Application, application_id).status
        assert history[-1].comment == "Решение"


def test_concurrent_cancel_and_approval_preserve_final_state(client):
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Concurrent cancellation and decision require PostgreSQL row locks")
    application_id, _, volunteer_id, headers = pending(client)
    owner_headers = {**headers, "Cookie": f"session={client.cookies.get('session')}"}
    volunteer_headers = login(client)
    volunteer_headers["Cookie"] = f"session={client.cookies.get('session')}"
    with Session(engine) as db, ThreadPoolExecutor(max_workers=2) as executor:
        db.scalar(select(User).where(User.id == volunteer_id).with_for_update())
        approval = executor.submit(
            client.post,
            f"/api/applications/{application_id}/decision",
            json={"status": "APPROVED", "comment": "Решение"},
            headers=owner_headers,
        )
        cancellation = executor.submit(
            client.post, f"/api/applications/{application_id}/cancel", headers=volunteer_headers
        )
        try:
            for future in [approval, cancellation]:
                with pytest.raises(TimeoutError):
                    future.result(timeout=0.5)
        finally:
            db.commit()
        approval_status = approval.result(timeout=15).status_code
        assert approval_status in {200, 409}
        assert cancellation.result(timeout=15).status_code == 200
    with Session(engine) as db:
        assert db.get(Application, application_id).status == "CANCELLED"
        history = list(db.scalars(select(ApplicationEvent).order_by(ApplicationEvent.id)))
        assert [item.to_status for item in history] == (
            ["PENDING", "APPROVED", "CANCELLED"]
            if approval_status == 200
            else ["PENDING", "CANCELLED"]
        )
        assert history[-1].points_delta == (-1 if approval_status == 200 else 0)
