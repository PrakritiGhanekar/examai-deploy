from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..auth import (
    create_exam_token,
    get_current_user,
    get_exam_session,
    hash_token,
    require_role,
    utcnow,
)
from ..database import get_db
from ..paper import PaperGenerationError, generate_paper

router = APIRouter(prefix="/exams", tags=["exams"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_exam_or_404(db: Session, exam_id: int) -> models.Exam:
    exam = db.query(models.Exam).filter(models.Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return exam


def _session_count(db: Session, exam_id: int) -> int:
    return (
        db.query(models.ExamSession)
        .filter(models.ExamSession.exam_id == exam_id)
        .count()
    )


def _block_if_sat(db: Session, exam_id: int, action: str) -> None:
    """
    Once students have started sitting an exam, its configuration is frozen —
    changing duration or question selection mid-flight would corrupt results.
    """
    if _session_count(db, exam_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot {action}: students have already started this exam.",
        )


def _ordered_exam_questions(db: Session, exam_id: int) -> List[models.ExamQuestion]:
    return (
        db.query(models.ExamQuestion)
        .options(
            joinedload(models.ExamQuestion.question).joinedload(models.Question.options)
        )
        .filter(models.ExamQuestion.exam_id == exam_id)
        .order_by(models.ExamQuestion.order_index, models.ExamQuestion.id)
        .all()
    )


def _attached_question_count(db: Session, exam_id: int) -> int:
    return (
        db.query(models.ExamQuestion)
        .filter(models.ExamQuestion.exam_id == exam_id)
        .count()
    )


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=schemas.ExamOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def create_exam(
    payload: schemas.ExamCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = models.Exam(
        title=payload.title,
        subject=payload.subject,
        duration_minutes=payload.duration_minutes,
        scheduled_start=payload.scheduled_start,
        scheduled_end=payload.scheduled_end,
        selection_rules=(
            payload.selection_rules.model_dump(mode="json", exclude_none=True)
            if payload.selection_rules
            else None
        ),
        randomize_questions=payload.randomize_questions,
        negative_marking_enabled=payload.negative_marking_enabled,
        webcam_monitoring_enabled=payload.webcam_monitoring_enabled,
        gaze_sensitivity=payload.gaze_sensitivity,
        max_tab_switch_warnings=payload.max_tab_switch_warnings,
        created_by=current_user.id,
    )
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return exam


# ---------------------------------------------------------------------------
# Get / filter / paginate
# ---------------------------------------------------------------------------

@router.get("", response_model=schemas.PaginatedExams)
def get_exams(
    subject: Optional[str] = Query(None, description="Filter by exact subject match"),
    is_published: Optional[bool] = Query(None, description="Filter by publication state"),
    search: Optional[str] = Query(None, description="Case-insensitive search within the title"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    query = db.query(models.Exam)

    # Students must never see drafts — an unpublished exam is not sittable.
    if current_user.role == models.Role.student:
        query = query.filter(models.Exam.is_published.is_(True))
    elif is_published is not None:
        query = query.filter(models.Exam.is_published.is_(is_published))

    if subject:
        query = query.filter(models.Exam.subject == subject)
    if search:
        query = query.filter(models.Exam.title.ilike(f"%{search}%"))

    total = query.count()
    items = (
        query.order_by(models.Exam.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return schemas.PaginatedExams(total=total, limit=limit, offset=offset, items=items)


@router.get("/{exam_id}", response_model=schemas.ExamOut)
def get_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = _get_exam_or_404(db, exam_id)
    if current_user.role == models.Role.student and not exam.is_published:
        # Same 404 as a missing exam: don't leak the existence of drafts.
        raise HTTPException(status_code=404, detail="Exam not found.")
    return exam


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------

@router.put(
    "/{exam_id}",
    response_model=schemas.ExamOut,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def update_exam(
    exam_id: int,
    payload: schemas.ExamUpdate,
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    _block_if_sat(db, exam_id, "modify this exam")

    update_data = payload.model_dump(exclude_unset=True, exclude={"selection_rules"})

    # Cross-field checks need the merged result, not just the submitted fields.
    merged_start = update_data.get("scheduled_start", exam.scheduled_start)
    merged_end = update_data.get("scheduled_end", exam.scheduled_end)
    merged_duration = update_data.get("duration_minutes", exam.duration_minutes)
    try:
        schemas.validate_exam_window(merged_start, merged_end, merged_duration)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        )

    for field, value in update_data.items():
        setattr(exam, field, value)

    if "selection_rules" in payload.model_fields_set:
        exam.selection_rules = (
            payload.selection_rules.model_dump(mode="json", exclude_none=True)
            if payload.selection_rules
            else None
        )

    if exam.randomize_questions and exam.selection_rules is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="randomize_questions requires selection_rules — there is nothing to randomize from.",
        )

    db.commit()
    db.refresh(exam)
    return exam


# ---------------------------------------------------------------------------
# Publish / unpublish
# ---------------------------------------------------------------------------

@router.post(
    "/{exam_id}/publish",
    response_model=schemas.ExamOut,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def publish_exam(exam_id: int, db: Session = Depends(get_db)):
    exam = _get_exam_or_404(db, exam_id)

    # A publishable exam must be able to produce a paper: either questions are
    # attached explicitly, or selection rules can draw them at entry.
    if not exam.randomize_questions and not _attached_question_count(db, exam_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot publish an exam with no questions attached.",
        )

    exam.is_published = True
    db.commit()
    db.refresh(exam)
    return exam


@router.post(
    "/{exam_id}/unpublish",
    response_model=schemas.ExamOut,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def unpublish_exam(exam_id: int, db: Session = Depends(get_db)):
    exam = _get_exam_or_404(db, exam_id)
    _block_if_sat(db, exam_id, "unpublish this exam")
    exam.is_published = False
    db.commit()
    db.refresh(exam)
    return exam


# ---------------------------------------------------------------------------
# Question attachment
# ---------------------------------------------------------------------------

@router.get("/{exam_id}/questions", response_model=List[schemas.ExamQuestionOut])
def get_exam_questions(
    exam_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = _get_exam_or_404(db, exam_id)
    if current_user.role == models.Role.student and not exam.is_published:
        raise HTTPException(status_code=404, detail="Exam not found.")

    return _ordered_exam_questions(db, exam_id)


@router.put(
    "/{exam_id}/questions",
    response_model=List[schemas.ExamQuestionOut],
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def set_exam_questions(
    exam_id: int,
    payload: schemas.ExamQuestionsSet,
    db: Session = Depends(get_db),
):
    _get_exam_or_404(db, exam_id)
    _block_if_sat(db, exam_id, "change the questions on this exam")

    requested_ids = [q.question_id for q in payload.questions]
    if requested_ids:
        found = {
            qid
            for (qid,) in db.query(models.Question.id)
            .filter(models.Question.id.in_(requested_ids))
            .all()
        }
        missing = sorted(set(requested_ids) - found)
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"question_id(s) not found: {missing}",
            )

    # Replace the paper wholesale — mirrors how question options are edited.
    db.query(models.ExamQuestion).filter(models.ExamQuestion.exam_id == exam_id).delete()
    for item in payload.questions:
        db.add(
            models.ExamQuestion(
                exam_id=exam_id,
                question_id=item.question_id,
                order_index=item.order_index,
                marks_override=item.marks_override,
            )
        )
    db.commit()

    return _ordered_exam_questions(db, exam_id)


# ---------------------------------------------------------------------------
# Exam access tokens
# ---------------------------------------------------------------------------

def _resolve_student(db: Session, requester: models.User, requested_id) -> models.User:
    """
    A student may only ever admit themselves. Admins and examiners must name a
    student explicitly, and it must actually be a student.
    """
    if requester.role == models.Role.student:
        if requested_id is not None and int(requested_id) != requester.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="A student can only request an access token for themselves.",
            )
        return requester

    if requested_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="student_id is required when an admin or examiner issues a token.",
        )

    student = (
        db.query(models.User)
        .filter(models.User.id == int(requested_id), models.User.role == models.Role.student)
        .first()
    )
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    return student


def _assert_exam_is_open(exam: models.Exam) -> None:
    if not exam.is_published:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This exam is not published.",
        )

    now = utcnow()
    if exam.scheduled_start and now < exam.scheduled_start:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This exam has not opened yet.",
        )
    if exam.scheduled_end and now > exam.scheduled_end:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This exam's window has closed.",
        )


def _issue_token(db: Session, exam_id: int, session: models.ExamSession) -> schemas.ExamAccessTokenOut:
    """
    Mint a token and record its hash, replacing whatever was there before.
    Rotation is the point: the previously issued token stops validating.
    """
    token, expires_at = create_exam_token(student_id=session.student_id, exam_id=exam_id)
    session.session_token_hash = hash_token(token)
    session.session_token_expires_at = expires_at
    db.commit()
    db.refresh(session)

    return schemas.ExamAccessTokenOut(
        access_token=token,
        exam_id=exam_id,
        student_id=session.student_id,
        session_id=session.id,
        expires_at=expires_at,
    )


@router.post(
    "/{exam_id}/access-token",
    response_model=schemas.ExamAccessTokenOut,
    status_code=status.HTTP_201_CREATED,
)
def issue_exam_access_token(
    exam_id: int,
    payload: Optional[schemas.ExamAccessTokenRequest] = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Admit a student to an exam. Requires a normal login token; returns an exam
    token bound to (exam_id, student_id). Issuing again rotates the token.
    """
    exam = _get_exam_or_404(db, exam_id)
    student = _resolve_student(db, current_user, payload.student_id if payload else None)
    _assert_exam_is_open(exam)

    session = (
        db.query(models.ExamSession)
        .filter(
            models.ExamSession.exam_id == exam_id,
            models.ExamSession.student_id == student.id,
        )
        .first()
    )

    if session is None:
        # The Weeks 3-4 engine owns started_at and the status transition to
        # in_progress; admission only creates the row.
        session = models.ExamSession(exam_id=exam_id, student_id=student.id)
        db.add(session)
        db.flush()
    elif session.status in (models.SessionStatus.submitted, models.SessionStatus.terminated):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This exam session is already {session.status.value}.",
        )

    return _issue_token(db, exam_id, session)


@router.post(
    "/{exam_id}/access-token/refresh",
    response_model=schemas.ExamAccessTokenOut,
)
def refresh_exam_access_token(
    exam_id: int,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    Exchange a still-valid exam token for a fresh one. Authenticated by the
    exam token itself, so no login token is needed mid-sitting.
    """
    exam = _get_exam_or_404(db, exam_id)
    _assert_exam_is_open(exam)
    return _issue_token(db, exam_id, session)


@router.get("/{exam_id}/session", response_model=schemas.ExamSessionOut)
def get_my_exam_session(
    session: models.ExamSession = Depends(get_exam_session),
):
    """Session state for the holder of a valid exam token."""
    return session


# ---------------------------------------------------------------------------
# Paper preview
# ---------------------------------------------------------------------------

@router.get(
    "/{exam_id}/paper/preview",
    response_model=List[schemas.QuestionOut],
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def preview_paper(
    exam_id: int,
    student_id: int = Query(..., description="Which student's paper to generate"),
    db: Session = Depends(get_db),
):
    """
    Show the exact paper a given student would be served. Examiner-only: the
    response includes which options are correct, so it must never be reachable
    by a student. Serving the paper to the student is the Weeks 3-4 session
    engine's job, and it will need to strip is_correct first.
    """
    exam = _get_exam_or_404(db, exam_id)

    student = (
        db.query(models.User)
        .filter(models.User.id == student_id, models.User.role == models.Role.student)
        .first()
    )
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    try:
        return generate_paper(db, exam, student_id)
    except PaperGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

@router.delete(
    "/{exam_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def delete_exam(exam_id: int, db: Session = Depends(get_db)):
    exam = _get_exam_or_404(db, exam_id)
    _block_if_sat(db, exam_id, "delete this exam")

    # exam_questions rows cascade via the Exam.exam_questions relationship.
    db.delete(exam)
    db.commit()
