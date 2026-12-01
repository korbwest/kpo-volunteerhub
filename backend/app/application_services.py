from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Application, ApplicationEvent, Project, User

ACTIVE_STATUSES = ("PENDING", "APPROVED")
APPLICATION_LIMIT = 10


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def cancellation_delta(status: str, starts_at: datetime, now: datetime) -> int:
    if status != "APPROVED":
        return 0
    return -5 if as_utc(now) >= as_utc(starts_at) else -1


def lock_volunteer(db: Session, user_id: int):
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise HTTPException(401, "Войдите в аккаунт")


def active_count(db: Session, user_id: int) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Application)
        .where(Application.volunteer_id == user_id, Application.status.in_(ACTIVE_STATUSES))
    )


def serialize_applications(
    db: Session, applications: list[Application], *, include_volunteer: bool = False
) -> list[dict]:
    if not applications:
        return []
    volunteers = (
        {
            user.id: user
            for user in db.scalars(
                select(User).where(User.id.in_({item.volunteer_id for item in applications}))
            )
        }
        if include_volunteer
        else {}
    )
    projects = {
        project.id: project
        for project in db.scalars(
            select(Project).where(Project.id.in_({item.project_id for item in applications}))
        )
    }
    histories: dict[int, list] = {item.id: [] for item in applications}
    for event in db.scalars(
        select(ApplicationEvent)
        .where(ApplicationEvent.application_id.in_(histories))
        .order_by(ApplicationEvent.id)
    ):
        histories[event.application_id].append(
            {
                "id": event.id,
                "from_status": event.from_status,
                "to_status": event.to_status,
                "points_delta": event.points_delta,
                "rating": event.rating,
                "comment": event.comment,
                "created_at": as_utc(event.created_at),
            }
        )
    result = []
    for item in applications:
        project = projects[item.project_id]
        result.append(
            {
                "id": item.id,
                "project_id": item.project_id,
                "status": item.status,
                "created_at": as_utc(item.created_at),
                "history": histories[item.id],
                "project": {
                    "id": project.id,
                    "title": project.title,
                    "status": project.status,
                    "starts_at": as_utc(project.starts_at),
                },
            }
        )
        if include_volunteer:
            volunteer = volunteers[item.volunteer_id]
            result[-1]["volunteer"] = {
                "id": volunteer.id,
                "name": volunteer.name,
                "avatar_url": volunteer.avatar_url,
                "city": volunteer.city,
            }
    return result
