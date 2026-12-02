from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.application_services import as_utc
from app.models import Notification, User
from app.routes.applications import volunteer
from app.security import csrf_guard, get_db

router = APIRouter(tags=["notifications"])


def serialize(notification: Notification) -> dict:
    return {
        "id": notification.id,
        "title": notification.title,
        "body": notification.body,
        "project_id": notification.project_id,
        "created_at": as_utc(notification.created_at),
        "read_at": as_utc(notification.read_at) if notification.read_at else None,
    }


@router.get("/my/notifications")
def notifications(
    unread_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(5, ge=1, le=100),
    user: User = Depends(volunteer),
    db: Session = Depends(get_db),
):
    statement = select(Notification).where(Notification.user_id == user.id)
    unread_count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
    )
    if unread_only:
        statement = statement.where(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    items = db.scalars(
        statement.order_by(Notification.id.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return {
        "items": [serialize(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "unread_count": unread_count,
    }


@router.post("/notifications/{notification_id}/read", dependencies=[Depends(csrf_guard)])
def mark_read(notification_id: int, user: User = Depends(volunteer), db: Session = Depends(get_db)):
    notification = db.scalar(
        select(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user.id)
        .with_for_update()
    )
    if notification is None:
        raise HTTPException(404, "Уведомление не найдено")
    if notification.read_at is None:
        notification.read_at = datetime.now(UTC)
        db.commit()
    return serialize(notification)
