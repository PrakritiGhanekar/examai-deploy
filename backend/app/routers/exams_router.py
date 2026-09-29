from collections import Counter
from typing import Dict, List, Optional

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
from ..scheduler import cancel_auto_submit, deadline_for, schedule_auto_submit
from ..submission import finalise_session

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


def _paper_type_counts(db: Session, exam: models.Exam) -> Dict[models.QuestionType, int]:
    """
    How many questions of each type this exam's paper will hold.

    A randomised exam has no fixed paper, so the answer comes from its
    selection rules — which is exactly what the draw will honour. A fixed exam
    is counted from the questions actually attached.
    """
    if exam.randomize_questions:
        rules = (exam.selection_rules or {}).get("question_type") or {}
        return {models.QuestionType(key): count for key, count in rules.items()}
    return Counter(row.question.question_type for row in _ordered_exam_questions(db, exam.id))


def _publishable_question_count(db: Session, exam: models.Exam) -> int:
    """
    How many questions this exam will actually put in front of a candidate.

    A randomised exam has no fixed list, so the number comes from its
    selection rules — which is what the draw will honour. Counting the
    attached rows for a randomised exam would measure the pool it draws from,
    not the paper anyone sits, and a 60-question bank drawing 5 would sail
    past a minimum it does not meet.
    """
    if not exam.randomize_questions:
        return _attached_question_count(db, exam.id)

    # Rules may state difficulty counts, question_type counts, or both.
    # SelectionRules already guarantees the two totals agree when both are
    # given, so either dimension answers the question — but only reading
    # question_type would report zero for a rules set written purely by
    # difficulty, which is a perfectly ordinary way to write one.
    rules = exam.selection_rules or {}
    for dimension in ("difficulty", "question_type"):
        counts = rules.get(dimension) or {}
        if counts:
            return sum(counts.values())
    return 0


def publish_blocker(db: Session, exam: models.Exam) -> Optional[str]:
    """
    Why this exam cannot be published, or None if it can.

    The same checks publish_exam runs, in the same order, without the write.
    The publish screen asks this so its buttons cannot promise something the
    endpoint will refuse — and so the reason it shows is the reason the
    endpoint would actually give.
    """
    try:
        _assert_standard_shape(db, exam)
        _assert_long_enough(db, exam)
        _assert_total_marks(db, exam)
    except HTTPException as exc:
        return exc.detail
    return None


def _assert_long_enough(db: Session, exam: models.Exam) -> None:
    """
    Refuse to publish a paper shorter than the platform minimum.

    Checked at publish rather than at creation: an exam is built up question
    by question, and blocking a half-finished draft from being saved would
    make it impossible to write one. Publication is the moment it stops being
    a draft, so it is the moment the rule applies.
    """
    # Standard papers have their own total-dependent exact size (11/22/33/55)
    # and are fully checked by _assert_standard_shape.
    if exam.standard_paper:
        return

    count = _publishable_question_count(db, exam)
    if count >= schemas.MINIMUM_PUBLISHED_PAPER_SIZE:
        return

    shortfall = schemas.MINIMUM_PUBLISHED_PAPER_SIZE - count
    if exam.randomize_questions:
        detail = (
            f"This exam's selection rules draw {count} question(s); the minimum for a "
            f"published exam is {schemas.MINIMUM_PUBLISHED_PAPER_SIZE}. "
            f"Raise the rule counts by {shortfall} before publishing."
        )
    else:
        detail = (
            f"This exam has {count} question(s); the minimum for a published exam is "
            f"{schemas.MINIMUM_PUBLISHED_PAPER_SIZE}. "
            f"Attach {shortfall} more before publishing."
        )
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _assert_standard_shape(db: Session, exam: models.Exam) -> None:
    """No-op unless the exam opted in to its total-dependent standard shape."""
    if not exam.standard_paper:
        return
    try:
        schemas.validate_standard_paper(_paper_type_counts(db, exam), exam.total_marks)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _assert_total_marks(db: Session, exam: models.Exam) -> None:
    """A fixed paper's effective question marks must equal its chosen scale."""
    if exam.randomize_questions:
        # Random papers currently draw directly from bank questions and do not
        # have per-sitting ExamQuestion overrides to validate here.
        return

    rows = _ordered_exam_questions(db, exam.id)
    actual = sum(
        float(row.marks_override)
        if row.marks_override is not None
        else float(row.question.max_marks or 0)
        for row in rows
    )
    if abs(actual - float(exam.total_marks)) > 1e-9:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"This paper carries {actual:g} marks, but its selected total is "
                f"{exam.total_marks}. Adjust the question marks so they add up exactly."
            ),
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
        total_marks=payload.total_marks,
        scheduled_start=payload.scheduled_start,
        scheduled_end=payload.scheduled_end,
        selection_rules=(
            payload.selection_rules.model_dump(mode="json", exclude_none=True)
            if payload.selection_rules
            else None
        ),
        randomize_questions=payload.randomize_questions,
        standard_paper=payload.standard_paper,
        negative_marking_enabled=payload.negative_marking_enabled,
        multi_select_scoring=payload.multi_select_scoring,
        webcam_monitoring_enabled=payload.webcam_monitoring_enabled,
        gaze_sensitivity=payload.gaze_sensitivity,
        max_tab_switch_warnings=payload.max_tab_switch_warnings,
        review_suspicion_threshold=payload.review_suspicion_threshold,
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

    # Both standard_paper and selection_rules can change in one request, so the
    # rules are re-checked against the merged result rather than the payload.
    if exam.standard_paper:
        try:
            schemas.validate_standard_selection_rules(
                schemas.SelectionRules(**exam.selection_rules) if exam.selection_rules else None,
                exam.total_marks,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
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

    # Publishing is the last moment the shape can be checked before students
    # are handed the paper.
    #
    # Shape first, then length. For a standard paper the shape rule is the
    # stricter of the two — exactly twenty, in a set type mix — so it subsumes
    # the minimum, and running it first means a nineteen-question standard
    # paper gets the message that also names the missing types rather than a
    # bare "add one more".
    _assert_standard_shape(db, exam)
    _assert_long_enough(db, exam)
    _assert_total_marks(db, exam)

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
# Sitting the exam
# ---------------------------------------------------------------------------
#
# The minimum needed for a student to open a paper, save answers and hand it
# in. Everything is authenticated by the exam token via get_exam_session, so a
# login token cannot reach any of it and a token issued for another exam is
# refused. Automatic marking, AI grading, proctoring and results are the
# Weeks 3-4 and 5-6 engines and are deliberately absent here.


def _deadline(exam: models.Exam, session: models.ExamSession):
    """
    When this sitting must end, in server time: whichever comes first of the
    student's own duration counted from when they started, and the close of
    the exam window. None until the sitting has started.

    Delegates to the scheduler's definition rather than repeating the formula.
    The scheduler decides when a paper is auto-submitted and this decides when
    the candidate is told to stop; two copies of that arithmetic would mean the
    countdown could hit zero at a different moment from the submission.
    """
    return deadline_for(exam, session)


def _seconds_remaining(exam: models.Exam, session: models.ExamSession) -> int:
    """
    Computed here and nowhere else. The client is sent this number and a
    server timestamp to count down from, so a tampered client clock changes
    what the candidate sees but not what the server will accept.
    """
    deadline = _deadline(exam, session)
    if deadline is None:
        return exam.duration_minutes * 60
    return max(0, int((deadline - utcnow()).total_seconds()))


def _assert_time_left(exam: models.Exam, session: models.ExamSession) -> None:
    if _seconds_remaining(exam, session) <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Time is up for this exam — no further answers can be saved.",
        )


def _assert_started(session: models.ExamSession) -> None:
    if session.started_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This exam has not been started. Fetch the paper first.",
        )


def _saved_answers(db: Session, session_id: int) -> List[models.Answer]:
    return (
        db.query(models.Answer)
        .filter(models.Answer.session_id == session_id)
        .order_by(models.Answer.question_id)
        .all()
    )


def _student_paper(db: Session, exam: models.Exam, student_id: int) -> List[models.Question]:
    try:
        return generate_paper(db, exam, student_id)
    except PaperGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _student_questions_with_exam_marks(
    db: Session,
    exam: models.Exam,
    questions: List[models.Question],
) -> List[schemas.StudentQuestionOut]:
    """Expose exam-specific overrides without mutating reusable bank rows."""
    overrides = {}
    if not exam.randomize_questions:
        overrides = {
            row.question_id: float(row.marks_override)
            for row in _ordered_exam_questions(db, exam.id)
            if row.marks_override is not None
        }

    return [
        schemas.StudentQuestionOut.model_validate(question).model_copy(
            update={"max_marks": overrides.get(question.id, float(question.max_marks or 0))}
        )
        for question in questions
    ]


@router.get("/{exam_id}/paper", response_model=schemas.StudentPaperOut)
def get_my_paper(
    exam_id: int,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    The student's own paper, with every trace of the answer key removed.

    This is not /paper/preview with a filter bolted on: the response is
    serialised through StudentQuestionOut, which has no is_correct and no
    model_answer field at all, so neither can leak however the underlying
    question rows are loaded.

    The first call starts the clock — the exam token is issued at admission,
    which happens before the candidate is ready, so admission alone must not
    begin the timer.
    """
    exam = _get_exam_or_404(db, exam_id)

    if session.started_at is None:
        # Only checked when starting. A candidate already sitting keeps their
        # paper on reload even if the window closes underneath them; the clock
        # is clamped to the window end, so they simply see no time remaining.
        _assert_exam_is_open(exam)
        session.started_at = utcnow()
        session.status = models.SessionStatus.in_progress
        db.commit()
        db.refresh(session)

        # The clock is now running, so arm the job that will hand the paper in
        # if the candidate does not. Armed here rather than at admission
        # because the deadline is not knowable until started_at exists.
        deadline = deadline_for(exam, session)
        if deadline:
            schedule_auto_submit(session.id, deadline)

    questions = _student_questions_with_exam_marks(
        db,
        exam,
        _student_paper(db, exam, session.student_id),
    )

    return schemas.StudentPaperOut(
        exam_id=exam.id,
        session_id=session.id,
        title=exam.title,
        subject=exam.subject,
        duration_minutes=exam.duration_minutes,
        total_marks=exam.total_marks,
        status=session.status,
        started_at=session.started_at,
        server_time=utcnow(),
        seconds_remaining=_seconds_remaining(exam, session),
        questions=questions,
        answers=_saved_answers(db, session.id),
    )


@router.post("/{exam_id}/answers", response_model=schemas.AnswerSaveResult)
def save_answers(
    exam_id: int,
    payload: schemas.AnswerSave,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    Upsert a batch of answers. The client re-sends whatever it holds, so an
    autosave needs no change tracking and a dropped request costs nothing.
    """
    exam = _get_exam_or_404(db, exam_id)
    _assert_started(session)
    _assert_time_left(exam, session)

    # A student may only answer the questions on their own paper. Without this,
    # the endpoint would accept an answer to any question id in the bank.
    paper = {question.id: question for question in _student_paper(db, exam, session.student_id)}
    unknown = sorted({item.question_id for item in payload.answers} - set(paper))
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"question_id(s) not on this student's paper: {unknown}",
        )

    for item in payload.answers:
        question = paper[item.question_id]
        if item.selected_option_ids:
            valid = {option.id for option in question.options}
            stray = sorted(set(item.selected_option_ids) - valid)
            if stray:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"option_id(s) {stray} do not belong to question {question.id}."
                    ),
                )
            if question.question_type == models.QuestionType.mcq and len(set(item.selected_option_ids)) > 1:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Question {question.id} is single-choice; only one option may be selected.",
                )

    existing = {answer.question_id: answer for answer in _saved_answers(db, session.id)}
    for item in payload.answers:
        answer = existing.get(item.question_id)
        if answer is None:
            answer = models.Answer(session_id=session.id, question_id=item.question_id)
            db.add(answer)
            existing[item.question_id] = answer
        answer.selected_option_ids = item.selected_option_ids
        answer.text_answer = item.text_answer
        if item.answer_language is not None:
            answer.answer_language = item.answer_language
        answer.image_answer_url = item.image_answer_url
        if item.is_flagged is not None:
            answer.is_flagged = item.is_flagged

    db.commit()

    return schemas.AnswerSaveResult(
        saved=len(payload.answers),
        seconds_remaining=_seconds_remaining(exam, session),
        answers=_saved_answers(db, session.id),
    )


@router.post("/{exam_id}/submit", response_model=schemas.ExamSessionOut)
def submit_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    Hand the paper in. Terminal: get_exam_session refuses a submitted session,
    so the token cannot write anything afterwards and a second submit is a 409.

    Submitting after time has expired is allowed on purpose — the answers were
    already refused once the clock ran out, and refusing the submit too would
    strand the session open.

    Goes through the same finalise_session the scheduler uses, so a paper
    handed in by hand and one handed in by the clock are marked identically.
    """
    _get_exam_or_404(db, exam_id)
    _assert_started(session)

    # Disarm first: the job firing against an already-submitted session is
    # harmless — it re-checks the status — but leaving it armed keeps a
    # reference to a finished sitting alive until its deadline passes.
    cancel_auto_submit(session.id)

    finalise_session(db, session, auto=False)
    db.refresh(session)
    return session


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
