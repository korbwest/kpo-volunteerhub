from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Application, ApplicationEvent, User

CATEGORY_POINTS = {"ANIMALS": 15, "ECOLOGY": 10, "SOCIAL": 20, "CULTURE": 10, "EDUCATION": 25}
GRADE_NAMES = {1: "Семечко", 2: "Проросток", 3: "Подросший", 4: "Видавший", 5: "Ветеран"}


def grade_for(completed_count: int, average_rating: float | None) -> int:
    if completed_count == 0:
        return 1
    if completed_count <= 3:
        return 2
    if completed_count <= 6:
        return 3
    if completed_count > 15 and average_rating is not None and average_rating > 7:
        return 5
    return 4


def volunteer_statistics(db: Session, user_id: int) -> dict:
    # Aggregate in one statement so a concurrent completion cannot mix snapshots.
    averages = (
        select(
            Application.volunteer_id.label("user_id"),
            func.avg(ApplicationEvent.rating).label("average"),
        )
        .join(ApplicationEvent)
        .join(User, User.id == Application.volunteer_id)
        .where(
            User.role == "VOLUNTEER",
            Application.status == "COMPLETED",
            ApplicationEvent.to_status == "COMPLETED",
            ApplicationEvent.rating.is_not(None),
        )
        .group_by(Application.volunteer_id)
        .cte("averages")
    )
    average = select(averages.c.average).where(averages.c.user_id == user_id).scalar_subquery()
    points = (
        select(func.coalesce(func.sum(ApplicationEvent.points_delta), 0))
        .join(Application, Application.id == ApplicationEvent.application_id)
        .where(Application.volunteer_id == user_id)
        .scalar_subquery()
    )
    completed = (
        select(func.count())
        .select_from(Application)
        .where(Application.volunteer_id == user_id, Application.status == "COMPLETED")
        .scalar_subquery()
    )
    better = (
        select(func.count())
        .select_from(averages)
        .where(averages.c.average > average)
        .scalar_subquery()
    )
    total = select(func.count()).select_from(averages).scalar_subquery()
    balance, count, mean, higher, rated = db.execute(
        select(points, completed, average, better, total)
    ).one()
    grade = grade_for(count, mean)
    return {
        "points": balance,
        "completed_count": count,
        "average_rating": float(mean) if mean is not None else None,
        "rank": higher + 1 if mean is not None else None,
        "rated_volunteers": rated,
        "grade": grade,
        "grade_name": GRADE_NAMES[grade],
    }
