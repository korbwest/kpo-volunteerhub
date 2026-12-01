from concurrent.futures import ThreadPoolExecutor, TimeoutError

import pytest
from conftest import login
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_completion import approved

from app.models import Application, ApplicationEvent, User
from app.rating_services import volunteer_statistics


@pytest.mark.parametrize("competing", ["same", "different", "cancel"])
def test_completion_serializes_rewards_and_cancellation(client, competing):
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Completion races require PostgreSQL row locks")
    app_id, _, volunteer_id, headers = approved(client)
    owner_headers = {**headers, "Cookie": f"session={client.cookies.get('session')}"}
    path = f"/api/applications/{app_id}/complete"
    second_path = path
    second_options = {"headers": owner_headers, "json": {"rating": 8 if competing == "same" else 9}}
    if competing == "cancel":
        volunteer_headers = login(client)
        volunteer_headers["Cookie"] = f"session={client.cookies.get('session')}"
        second_path = f"/api/applications/{app_id}/cancel"
        second_options = {"headers": volunteer_headers}
    with Session(engine) as db, ThreadPoolExecutor(max_workers=2) as executor:
        db.scalar(select(User).where(User.id == volunteer_id).with_for_update())
        first = executor.submit(client.post, path, json={"rating": 8}, headers=owner_headers)
        second = executor.submit(client.post, second_path, **second_options)
        try:
            for future in [first, second]:
                with pytest.raises(TimeoutError):
                    future.result(timeout=0.5)
        finally:
            db.commit()
        first_status, second_status = (
            first.result(timeout=15).status_code,
            second.result(timeout=15).status_code,
        )
    with Session(engine) as db:
        rewards = list(
            db.scalars(select(ApplicationEvent).where(ApplicationEvent.to_status == "COMPLETED"))
        )
        stats = volunteer_statistics(db, volunteer_id)
        if competing == "cancel":
            assert first_status in {200, 409}
            assert second_status == 200
            assert db.get(Application, app_id).status == "CANCELLED"
            assert len(rewards) == (1 if first_status == 200 else 0)
            assert stats["points"] == (0 if first_status == 200 else -5)
            assert stats["average_rating"] is None
            assert stats["completed_count"] == 0
        else:
            assert sorted([first_status, second_status]) == (
                [200, 200] if competing == "same" else [200, 409]
            )
            assert len(rewards) == 1
            assert stats["points"] == 15
            assert stats["completed_count"] == 1
            assert stats["average_rating"] == rewards[0].rating
