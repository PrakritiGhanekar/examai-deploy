"""Administrator-only platform operations and live dashboard aggregates."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..auth import require_role, utcnow
from ..database import get_db
from .dashboard_router import FLAGGED_THRESHOLD, OPEN_STATUSES


router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_role("Admin"))],
)


@router.get("/overview", response_model=schemas.AdminOverviewOut)
def admin_overview(db: Session = Depends(get_db)):
    """Return current, database-backed health figures for the whole platform."""
    role_rows = db.query(models.User.role, func.count(models.User.id)).group_by(models.User.role).all()
    roles = {role: int(count) for role, count in role_rows}

    total_exams = db.query(func.count(models.Exam.id)).scalar() or 0
    published_exams = (
        db.query(func.count(models.Exam.id)).filter(models.Exam.is_published.is_(True)).scalar() or 0
    )
    live_sessions = (
        db.query(func.count(models.ExamSession.id))
        .filter(models.ExamSession.status == models.SessionStatus.in_progress)
        .scalar()
        or 0
    )
    submitted_sessions = (
        db.query(func.count(models.ExamSession.id))
        .filter(
            models.ExamSession.status.in_(
                (models.SessionStatus.submitted, models.SessionStatus.terminated)
            )
        )
        .scalar()
        or 0
    )
    flagged_sessions = (
        db.query(func.count(models.ExamSession.id))
        .filter(models.ExamSession.suspicion_score >= FLAGGED_THRESHOLD)
        .scalar()
        or 0
    )
    pending_reviews = (
        db.query(func.count(models.Answer.id))
        .filter(models.Answer.grading_status.in_(OPEN_STATUSES))
        .scalar()
        or 0
    )
    unused_invites = (
        db.query(func.count(models.RegistrationCode.id))
        .filter(
            models.RegistrationCode.used_by.is_(None),
            or_(
                models.RegistrationCode.expires_at.is_(None),
                models.RegistrationCode.expires_at > utcnow(),
            ),
        )
        .scalar()
        or 0
    )

    return schemas.AdminOverviewOut(
        total_users=sum(roles.values()),
        students=roles.get(models.Role.student, 0),
        examiners=roles.get(models.Role.examiner, 0),
        admins=roles.get(models.Role.admin, 0),
        total_exams=int(total_exams),
        published_exams=int(published_exams),
        draft_exams=int(total_exams - published_exams),
        live_sessions=int(live_sessions),
        submitted_sessions=int(submitted_sessions),
        flagged_sessions=int(flagged_sessions),
        pending_reviews=int(pending_reviews),
        unused_invites=int(unused_invites),
    )


@router.get("/users", response_model=schemas.PaginatedAdminUsers)
def admin_users(
    search: str = Query(default="", max_length=120),
    role: Optional[models.Role] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Search every account and include activity totals without N+1 queries."""
    query = db.query(models.User)
    if role is not None:
        query = query.filter(models.User.role == role)
    cleaned = search.strip().lower()
    if cleaned:
        pattern = f"%{cleaned}%"
        query = query.filter(
            or_(func.lower(models.User.name).like(pattern), func.lower(models.User.email).like(pattern))
        )

    total = query.count()
    users = query.order_by(models.User.created_at.desc(), models.User.id.desc()).offset(offset).limit(limit).all()
    user_ids = [user.id for user in users]

    def counts(model, owner_column):
        if not user_ids:
            return {}
        return dict(
            db.query(owner_column, func.count(model.id))
            .filter(owner_column.in_(user_ids))
            .group_by(owner_column)
            .all()
        )

    session_counts = counts(models.ExamSession, models.ExamSession.student_id)
    exam_counts = counts(models.Exam, models.Exam.created_by)
    grading_counts = counts(models.Answer, models.Answer.graded_by)

    return schemas.PaginatedAdminUsers(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            schemas.AdminUserOut(
                id=user.id,
                name=user.name,
                email=user.email,
                role=user.role,
                is_active=user.is_active,
                created_at=user.created_at,
                sessions_count=int(session_counts.get(user.id, 0)),
                exams_created=int(exam_counts.get(user.id, 0)),
                answers_graded=int(grading_counts.get(user.id, 0)),
            )
            for user in users
        ],
    )


@router.patch("/users/{user_id}/status", response_model=schemas.AdminUserOut)
def update_user_status(
    user_id: int,
    payload: schemas.AdminUserStatusUpdate,
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(require_role("Admin")),
):
    """Suspend or restore an account while preserving its audit history."""
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.id == current_admin.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You cannot suspend your own administrator account.",
        )

    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return schemas.AdminUserOut(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        sessions_count=db.query(func.count(models.ExamSession.id)).filter(
            models.ExamSession.student_id == user.id
        ).scalar() or 0,
        exams_created=db.query(func.count(models.Exam.id)).filter(
            models.Exam.created_by == user.id
        ).scalar() or 0,
        answers_graded=db.query(func.count(models.Answer.id)).filter(
            models.Answer.graded_by == user.id
        ).scalar() or 0,
    )


@router.get("/recent-sessions", response_model=List[schemas.AdminSessionOut])
def recent_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(models.ExamSession)
        .options(joinedload(models.ExamSession.student), joinedload(models.ExamSession.exam))
        .order_by(models.ExamSession.id.desc())
        .limit(limit)
        .all()
    )
    return [
        schemas.AdminSessionOut(
            session_id=session.id,
            student_id=session.student_id,
            student_name=session.student.name,
            exam_id=session.exam_id,
            exam_title=session.exam.title,
            status=session.status,
            suspicion_score=session.suspicion_score,
            auto_submitted=session.auto_submitted,
            started_at=session.started_at,
            submitted_at=session.submitted_at,
        )
        for session in sessions
    ]
