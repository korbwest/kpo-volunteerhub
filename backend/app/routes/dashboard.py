from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import Application, Project, User
from app.security import get_db, organizer

router = APIRouter(tags=["dashboard"])


@router.get("/organizer/dashboard")
def dashboard(user: User = Depends(organizer), db: Session = Depends(get_db)):
    by_status = dict.fromkeys(("DRAFT", "PUBLISHED", "ARCHIVED"), 0)
    by_status.update(
        dict(
            db.execute(
                select(Project.status, func.count())
                .where(Project.owner_id == user.id)
                .group_by(Project.status)
            ).all()
        )
    )
    participating = Application.status.in_(("APPROVED", "COMPLETED"))
    participants = func.count(func.distinct(case((participating, Application.volunteer_id))))
    pending = func.count(case((Application.status == "PENDING", 1)))
    completed = func.count(case((Application.status == "COMPLETED", 1)))
    participant_count, pending_count, completed_count = db.execute(
        select(participants, pending, completed)
        .select_from(Application)
        .join(Project)
        .where(Project.owner_id == user.id)
    ).one()
    recent = list(
        db.scalars(
            select(Project).where(Project.owner_id == user.id).order_by(Project.id.desc()).limit(5)
        )
    )
    counts = (
        {
            row.project_id: row
            for row in db.execute(
                select(
                    Application.project_id,
                    participants.label("participants"),
                    pending.label("pending"),
                )
                .where(Application.project_id.in_([project.id for project in recent]))
                .group_by(Application.project_id)
            )
        }
        if recent
        else {}
    )
    return {
        "project_count": sum(by_status.values()),
        "projects_by_status": by_status,
        "participant_count": participant_count,
        "pending_count": pending_count,
        "completed_count": completed_count,
        "recent_projects": [
            {
                "id": project.id,
                "title": project.title,
                "status": project.status,
                "participant_count": counts[project.id].participants if project.id in counts else 0,
                "pending_count": counts[project.id].pending if project.id in counts else 0,
            }
            for project in recent
        ],
    }
