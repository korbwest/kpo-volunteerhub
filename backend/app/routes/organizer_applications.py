from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.application_services import as_utc, lock_volunteer, serialize_applications
from app.models import Application, ApplicationEvent, Project, User
from app.notification_services import notify_volunteer
from app.rating_services import CATEGORY_POINTS
from app.schemas import ApplicationCompletion, ApplicationDecision, ApplicationStatus
from app.security import csrf_guard, get_db, organizer

router = APIRouter(tags=["organizer applications"])


@router.get("/organizer/applications")
def organizer_applications(
    project_id: int | None = None,
    status: ApplicationStatus | None = None,
    search: str = Query("", max_length=160),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    user: User = Depends(organizer),
    db: Session = Depends(get_db),
):
    statement = (
        select(Application)
        .join(Project)
        .join(User, Application.volunteer_id == User.id)
        .where(Project.owner_id == user.id)
    )
    if project_id is not None:
        project = db.get(Project, project_id)
        if project is None or project.owner_id != user.id:
            raise HTTPException(404, "Проект не найден")
        statement = statement.where(Application.project_id == project_id)
    if status is not None:
        statement = statement.where(Application.status == status)
    if search.strip():
        statement = statement.where(
            or_(
                User.name.icontains(search.strip(), autoescape=True),
                Project.title.icontains(search.strip(), autoescape=True),
            )
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    items = list(
        db.scalars(
            statement.order_by(Application.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return {
        "items": serialize_applications(db, items, include_volunteer=True),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/volunteers/{volunteer_id}")
def volunteer_profile(
    volunteer_id: int, user: User = Depends(organizer), db: Session = Depends(get_db)
):
    applicant = db.scalar(
        select(Application.id)
        .join(Project)
        .where(Application.volunteer_id == volunteer_id, Project.owner_id == user.id)
        .limit(1)
    )
    volunteer = db.get(User, volunteer_id) if applicant is not None else None
    if volunteer is None or volunteer.role != "VOLUNTEER":
        raise HTTPException(404, "Профиль волонтёра не найден")
    return {
        field: getattr(volunteer, field)
        for field in ("id", "name", "avatar_url", "city", "description", "skills", "interests")
    }


@router.post("/applications/{application_id}/decision", dependencies=[Depends(csrf_guard)])
def decide(
    application_id: int,
    data: ApplicationDecision,
    user: User = Depends(organizer),
    db: Session = Depends(get_db),
):
    reference = db.execute(
        select(Application.volunteer_id, Application.project_id)
        .join(Project)
        .where(Application.id == application_id, Project.owner_id == user.id)
    ).first()
    if reference is None:
        raise HTTPException(404, "Заявка не найдена")
    lock_volunteer(db, reference.volunteer_id)
    project = db.scalar(select(Project).where(Project.id == reference.project_id).with_for_update())
    if project is None or project.owner_id != user.id:
        raise HTTPException(404, "Заявка не найдена")
    application = db.scalar(
        select(Application).where(Application.id == application_id).with_for_update()
    )
    if application.status != "PENDING":
        last_event = db.scalar(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id == application_id)
            .order_by(ApplicationEvent.id.desc())
            .limit(1)
        )
        if (
            application.status == data.status
            and last_event is not None
            and last_event.from_status == "PENDING"
            and last_event.to_status == data.status
            and last_event.comment == data.comment
        ):
            return serialize_applications(db, [application], include_volunteer=True)[0]
        raise HTTPException(409, "Заявка уже обработана или отменена. Обновите список")
    if project.status != "PUBLISHED":
        raise HTTPException(409, "Рассмотрение заявок доступно только для опубликованного проекта")
    event = ApplicationEvent(
        application_id=application.id,
        from_status="PENDING",
        to_status=data.status,
        points_delta=0,
        comment=data.comment,
        created_at=datetime.now(UTC),
    )
    db.add(event)
    application.status = data.status
    notify_volunteer(db, application, project, event)
    db.commit()
    return serialize_applications(db, [application], include_volunteer=True)[0]


@router.post("/applications/{application_id}/complete", dependencies=[Depends(csrf_guard)])
def complete(
    application_id: int,
    data: ApplicationCompletion,
    user: User = Depends(organizer),
    db: Session = Depends(get_db),
):
    reference = db.execute(
        select(Application.volunteer_id, Application.project_id)
        .join(Project)
        .where(Application.id == application_id, Project.owner_id == user.id)
    ).first()
    if reference is None:
        raise HTTPException(404, "Заявка не найдена")
    lock_volunteer(db, reference.volunteer_id)
    project = db.scalar(select(Project).where(Project.id == reference.project_id).with_for_update())
    if project is None or project.owner_id != user.id:
        raise HTTPException(404, "Заявка не найдена")
    application = db.scalar(
        select(Application).where(Application.id == application_id).with_for_update()
    )
    if application.status == "COMPLETED":
        last_event = db.scalar(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id == application_id)
            .order_by(ApplicationEvent.id.desc())
            .limit(1)
        )
        if (
            last_event is not None
            and last_event.from_status == "APPROVED"
            and last_event.to_status == "COMPLETED"
            and last_event.rating == data.rating
            and last_event.comment == data.comment
        ):
            return serialize_applications(db, [application], include_volunteer=True)[0]
    if application.status != "APPROVED":
        raise HTTPException(409, "Завершить можно только одобренное участие. Обновите список")
    now = datetime.now(UTC)
    if project.status != "PUBLISHED" or as_utc(project.starts_at) > now:
        raise HTTPException(409, "Завершение доступно после начала опубликованного проекта")
    event = ApplicationEvent(
        application_id=application.id,
        from_status="APPROVED",
        to_status="COMPLETED",
        rating=data.rating,
        comment=data.comment,
        points_delta=CATEGORY_POINTS[project.category],
        created_at=now,
    )
    db.add(event)
    application.status = "COMPLETED"
    notify_volunteer(db, application, project, event)
    db.commit()
    return serialize_applications(db, [application], include_volunteer=True)[0]
