from sqlalchemy.orm import Session

from app.models import Application, ApplicationEvent, Notification, Project, User

TITLES = {
    "APPROVED": "Заявка одобрена",
    "REJECTED": "Заявка отклонена",
    "COMPLETED": "Участие завершено",
}


def notify_volunteer(
    db: Session, application: Application, project: Project, event: ApplicationEvent
):
    db.flush()
    volunteer = db.get(User, application.volunteer_id)
    body = f"Проект: {project.title}\n{TITLES[event.to_status]}."
    if event.to_status == "COMPLETED":
        body += f"\nОценка: {event.rating} / 10. Начислено баллов: {event.points_delta}."
    if event.comment:
        body += f"\nКомментарий организатора: {event.comment}"
    db.add(
        Notification(
            event_id=event.id,
            user_id=volunteer.id,
            project_id=project.id,
            title=TITLES[event.to_status],
            body=body,
            email=volunteer.email,
            created_at=event.created_at,
            next_attempt_at=event.created_at,
        )
    )
