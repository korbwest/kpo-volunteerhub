from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application_services import (
    APPLICATION_LIMIT,
    active_count,
    as_utc,
    cancellation_delta,
    lock_volunteer,
    serialize_applications,
)
from app.models import Application, ApplicationEvent, Project, User
from app.rating_services import volunteer_statistics
from app.schemas import ApplicationStatus
from app.security import csrf_guard, current_user, get_db

router = APIRouter(tags=["applications"])


def volunteer(user: User = Depends(current_user)):
    if user.role != "VOLUNTEER":
        raise HTTPException(403, "Действие доступно волонтёру")
    return user


@router.get("/my/statistics")
def my_statistics(user: User = Depends(volunteer), db: Session = Depends(get_db)):
    return volunteer_statistics(db, user.id)


@router.get("/my/applications")
def my_applications(
    project_id: int | None = None,
    status: ApplicationStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    user: User = Depends(volunteer),
    db: Session = Depends(get_db),
):
    statement = select(Application).where(Application.volunteer_id == user.id)
    if project_id is not None:
        statement = statement.where(Application.project_id == project_id)
    if status is not None:
        statement = statement.where(Application.status == status)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    items = list(
        db.scalars(
            statement.order_by(Application.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return {
        "items": serialize_applications(db, items),
        "total": total,
        "page": page,
        "page_size": page_size,
        "active_count": active_count(db, user.id),
        "limit": APPLICATION_LIMIT,
    }


@router.post(
    "/projects/{project_id}/applications", status_code=201, dependencies=[Depends(csrf_guard)]
)
def apply(project_id: int, user: User = Depends(volunteer), db: Session = Depends(get_db)):
    lock_volunteer(db, user.id)
    project = db.scalar(select(Project).where(Project.id == project_id).with_for_update())
    if project is None or project.status != "PUBLISHED":
        raise HTTPException(404, "Проект недоступен для подачи заявки")
    if (
        db.scalar(
            select(Application.id).where(
                Application.project_id == project_id, Application.volunteer_id == user.id
            )
        )
        is not None
    ):
        raise HTTPException(
            409, "Заявка на этот проект уже подавалась. Повторная подача недоступна"
        )
    now = datetime.now(UTC)
    if as_utc(project.starts_at) <= now:
        raise HTTPException(409, "Проект уже начался. Приём заявок закрыт")
    if active_count(db, user.id) >= APPLICATION_LIMIT:
        raise HTTPException(409, "Можно иметь не более 10 активных заявок")
    application = Application(
        project_id=project_id, volunteer_id=user.id, status="PENDING", created_at=now
    )
    db.add(application)
    try:
        db.flush()
        db.add(
            ApplicationEvent(
                application_id=application.id,
                from_status=None,
                to_status="PENDING",
                points_delta=0,
                created_at=now,
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Не удалось подать заявку. Обновите страницу") from None
    return serialize_applications(db, [application])[0]


@router.post("/applications/{application_id}/cancel", dependencies=[Depends(csrf_guard)])
def cancel(application_id: int, user: User = Depends(volunteer), db: Session = Depends(get_db)):
    lock_volunteer(db, user.id)
    project_id = db.scalar(
        select(Application.project_id).where(
            Application.id == application_id, Application.volunteer_id == user.id
        )
    )
    if project_id is None:
        raise HTTPException(404, "Заявка не найдена")
    project = db.scalar(select(Project).where(Project.id == project_id).with_for_update())
    application = db.scalar(
        select(Application).where(Application.id == application_id).with_for_update()
    )
    if application.status == "CANCELLED":
        return serialize_applications(db, [application])[0]
    now = datetime.now(UTC)
    points_delta = cancellation_delta(application.status, project.starts_at, now)
    if application.status == "COMPLETED":
        points_delta = -db.scalar(
            select(func.coalesce(func.sum(ApplicationEvent.points_delta), 0)).where(
                ApplicationEvent.application_id == application.id,
                ApplicationEvent.to_status == "COMPLETED",
            )
        )
    db.add(
        ApplicationEvent(
            application_id=application.id,
            from_status=application.status,
            to_status="CANCELLED",
            points_delta=points_delta,
            created_at=now,
        )
    )
    application.status = "CANCELLED"
    db.commit()
    return serialize_applications(db, [application])[0]
