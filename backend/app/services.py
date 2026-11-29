from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Application


def has_applications(db: Session, project_id: int, *, active_only: bool = False) -> bool:
    statement = select(Application.id).where(Application.project_id == project_id)
    if active_only:
        statement = statement.where(Application.status.in_(("PENDING", "APPROVED")))
    return db.scalar(statement.limit(1)) is not None


def ensure_editable(status: str):
    if status == "ARCHIVED":
        raise HTTPException(409, "Архивный проект доступен только для чтения")


def change_status(current: str, target: str) -> str:
    ensure_editable(current)
    return target
