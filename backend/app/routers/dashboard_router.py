"""
Aggregates for the dashboard screens.

These exist as their own endpoints rather than being assembled in the browser
from four list calls. A dashboard that fetches every session and counts them
client-side is fast on the demo data and unusable at three thousand sittings,
and the counts drift while the pages load. One query per tile, computed where
the data is.
"""

from __future__ import annotations

from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..auth import get_current_user, require_role, utcnow
from ..database import get_db

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

OPEN_STATUSES = (models.GradingStatus.pending, models.GradingStatus.ai_suggested)

# Suspicion at or above this is what the "flagged" tile counts. Kept here
# rather than per-exam because the tile is a cross-exam number and has to use
# one line for all of them.
FLAGGED_THRESHOLD = 40


@router.get(
    "/examiner",
    response_model=schemas.ExaminerOverviewOut,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def examiner_overview(db: Session = Depends(get_db)):
    """The metric row: what needs attention right now, not cumulative totals."""
    now = utcnow()

    active_exams = (
        db.query(func.count(models.Exam.id))
        .filter(
            models.Exam.is_published.is_(True),
            (models.Exam.scheduled_end.is_(None)) | (models.Exam.scheduled_end >= now),
        )
        .scalar()
        or 0
    )

    live_sessions = (
        db.query(func.count(models.ExamSession.id))
        .filter(models.ExamSession.status == models.SessionStatus.in_progress)
        .scalar()
        or 0
    )

    students_enrolled = (
        db.query(func.count(models.User.id)).filter(models.User.role == models.Role.student).scalar() or 0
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

    # Fully marked but not yet released: the queue an examiner can clear in one
    # click, as distinct from the one that needs reading.
    awaiting_publication = (
        db.query(func.count(models.Result.id))
        .filter(
            models.Result.is_published.is_(False),
            models.Result.pending_review_count == 0,
            models.Result.auto_scored_at.isnot(None),
        )
        .scalar()
        or 0
    )

    papers_marked_today = (
        db.query(func.count(models.ExamSession.id))
        .join(models.Result, models.Result.session_id == models.ExamSession.id)
        .filter(models.Result.auto_scored_at >= now - timedelta(days=1))
        .scalar()
        or 0
    )

    # Mean over published results only. Including provisional totals would move
    # the headline number every time an examiner marked one more answer.
    mean_percent = (
        db.query(func.avg(models.Result.total_score * 100.0 / models.Result.max_possible_score))
        .filter(
            models.Result.is_published.is_(True),
            models.Result.max_possible_score.isnot(None),
            models.Result.max_possible_score > 0,
        )
        .scalar()
    )

    return schemas.ExaminerOverviewOut(
        active_exams=active_exams,
        live_sessions=live_sessions,
        students_enrolled=students_enrolled,
        flagged_sessions=flagged_sessions,
        pending_reviews=pending_reviews,
        awaiting_publication=awaiting_publication,
        papers_marked_today=papers_marked_today,
        mean_score_percent=round(float(mean_percent), 1) if mean_percent is not None else None,
    )


@router.get(
    "/examiner/exams",
    response_model=List[schemas.ExamSummaryOut],
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def examiner_exam_list(
    db: Session = Depends(get_db),
    limit: int = Query(default=25, ge=1, le=100),
):
    """
    The exam table, with its per-exam counts.

    The counts are grouped subqueries rather than a loop of per-exam queries:
    the N+1 version is invisible on twelve exams and makes the page unusable on
    two hundred.
    """
    exams = (
        db.query(models.Exam)
        .order_by(models.Exam.created_at.desc())
        .limit(limit)
        .all()
    )
    exam_ids = [exam.id for exam in exams]
    if not exam_ids:
        return []

    question_counts = dict(
        db.query(models.ExamQuestion.exam_id, func.count(models.ExamQuestion.id))
        .filter(models.ExamQuestion.exam_id.in_(exam_ids))
        .group_by(models.ExamQuestion.exam_id)
        .all()
    )

    session_rows = (
        db.query(
            models.ExamSession.exam_id,
            func.count(models.ExamSession.id),
            func.sum(case((models.ExamSession.status == models.SessionStatus.in_progress, 1), else_=0)),
            func.sum(
                case(
                    (
                        models.ExamSession.status.in_(
                            (models.SessionStatus.submitted, models.SessionStatus.terminated)
                        ),
                        1,
                    ),
                    else_=0,
                )
            ),
            func.sum(case((models.ExamSession.suspicion_score >= FLAGGED_THRESHOLD, 1), else_=0)),
        )
        .filter(models.ExamSession.exam_id.in_(exam_ids))
        .group_by(models.ExamSession.exam_id)
        .all()
    )
    sessions = {row[0]: row[1:] for row in session_rows}

    pending_rows = (
        db.query(models.ExamSession.exam_id, func.count(models.Answer.id))
        .join(models.Answer, models.Answer.session_id == models.ExamSession.id)
        .filter(
            models.ExamSession.exam_id.in_(exam_ids),
            models.Answer.grading_status.in_(OPEN_STATUSES),
        )
        .group_by(models.ExamSession.exam_id)
        .all()
    )
    pending = dict(pending_rows)

    mean_rows = (
        db.query(
            models.ExamSession.exam_id,
            func.avg(models.Result.total_score * 100.0 / models.Result.max_possible_score),
        )
        .join(models.Result, models.Result.session_id == models.ExamSession.id)
        .filter(
            models.ExamSession.exam_id.in_(exam_ids),
            models.Result.max_possible_score.isnot(None),
            models.Result.max_possible_score > 0,
        )
        .group_by(models.ExamSession.exam_id)
        .all()
    )
    means = dict(mean_rows)

    from .exams_router import _publishable_question_count, publish_blocker

    summaries = []
    for exam in exams:
        total, in_progress, submitted, flagged = sessions.get(exam.id, (0, 0, 0, 0))
        mean = means.get(exam.id)
        blocker = publish_blocker(db, exam)
        summaries.append(
            schemas.ExamSummaryOut(
                exam_id=exam.id,
                title=exam.title,
                subject=exam.subject,
                duration_minutes=exam.duration_minutes,
                question_count=question_counts.get(exam.id, 0),
                is_published=bool(exam.is_published),
                scheduled_start=exam.scheduled_start,
                scheduled_end=exam.scheduled_end,
                sessions_total=int(total or 0),
                sessions_in_progress=int(in_progress or 0),
                sessions_submitted=int(submitted or 0),
                pending_reviews=int(pending.get(exam.id, 0)),
                flagged_sessions=int(flagged or 0),
                mean_score_percent=round(float(mean), 1) if mean is not None else None,
                publishable_question_count=_publishable_question_count(db, exam),
                minimum_questions=schemas.MINIMUM_PUBLISHED_PAPER_SIZE,
                is_ready_to_publish=blocker is None,
                blocking_reason=blocker,
            )
        )
    return summaries


# ---------------------------------------------------------------------------
# Student
# ---------------------------------------------------------------------------

def _card_state(
    exam: models.Exam,
    session: Optional[models.ExamSession],
    now,
) -> str:
    """
    Collapse exam window plus session status into the one word on the badge.

    Done server-side so the label and the actions offered beside it cannot
    disagree: "Submitted" with a Start button next to it is the bug this
    prevents.
    """
    if session is not None:
        if session.status == models.SessionStatus.in_progress:
            return "in_progress"
        if session.status in (models.SessionStatus.submitted, models.SessionStatus.terminated):
            result = session.result
            if result is not None and result.is_published:
                return "published"
            return "submitted"

    if exam.scheduled_start and exam.scheduled_start > now:
        return "scheduled"
    if exam.scheduled_end and exam.scheduled_end < now:
        return "closed"
    return "available"


@router.get("/student", response_model=List[schemas.StudentExamCardOut])
def student_dashboard(
    db: Session = Depends(get_db),
    student: models.User = Depends(get_current_user),
):
    """
    Every published exam this student can see, with their own state on each.

    Scores are only ever read off a published Result. A provisional total is
    real data and the examiner sees it, but showing a candidate a number that
    may move when their essay is marked would be worse than showing nothing.
    """
    now = utcnow()

    exams = (
        db.query(models.Exam)
        .filter(models.Exam.is_published.is_(True))
        .order_by(models.Exam.scheduled_start.asc().nullslast(), models.Exam.created_at.desc())
        .all()
    )
    exam_ids = [exam.id for exam in exams]

    question_counts = (
        dict(
            db.query(models.ExamQuestion.exam_id, func.count(models.ExamQuestion.id))
            .filter(models.ExamQuestion.exam_id.in_(exam_ids))
            .group_by(models.ExamQuestion.exam_id)
            .all()
        )
        if exam_ids
        else {}
    )

    sessions = {
        session.exam_id: session
        for session in db.query(models.ExamSession)
        .options(joinedload(models.ExamSession.result))
        .filter(
            models.ExamSession.student_id == student.id,
            models.ExamSession.exam_id.in_(exam_ids) if exam_ids else False,
        )
        .all()
    }

    from ..scheduler import deadline_for

    cards = []
    for exam in exams:
        session = sessions.get(exam.id)
        state = _card_state(exam, session, now)

        seconds_remaining = None
        if session is not None and session.status == models.SessionStatus.in_progress:
            deadline = deadline_for(exam, session)
            if deadline:
                seconds_remaining = max(0, int((deadline - now).total_seconds()))

        result = session.result if session else None
        published = result is not None and result.is_published
        percent = None
        if published and result.max_possible_score:
            percent = round(result.total_score * 100.0 / result.max_possible_score, 1)

        cards.append(
            schemas.StudentExamCardOut(
                exam_id=exam.id,
                title=exam.title,
                subject=exam.subject,
                duration_minutes=exam.duration_minutes,
                question_count=question_counts.get(exam.id, 0),
                scheduled_start=exam.scheduled_start,
                scheduled_end=exam.scheduled_end,
                state=state,
                session_id=session.id if session else None,
                seconds_remaining=seconds_remaining,
                submitted_at=session.submitted_at if session else None,
                total_score=result.total_score if published else None,
                max_possible_score=result.max_possible_score if published else None,
                score_percent=percent,
            )
        )
    return cards


@router.get("/student/results/{exam_id}", response_model=schemas.StudentResultFeedbackOut)
def student_result_feedback(
    exam_id: int,
    db: Session = Depends(get_db),
    student: models.User = Depends(get_current_user),
):
    """
    A candidate's own marked paper, once the result is published.

    Three things this refuses to do, each deliberate:

    It resolves the session from the signed-in user rather than taking a
    session id, so there is no id to tamper with and no way to ask for someone
    else's paper.

    It refuses an unpublished result. A provisional total exists the moment a
    paper is submitted, but releasing it would show a mark that moves once the
    essays are read — and would leak the answer key while other candidates are
    still sitting.

    It serialises through StudentAnswerFeedbackOut, which has no ai_score field
    at all, so the model's opinion cannot reach the candidate however the rows
    are loaded. They are told the mark and the examiner's reasoning; arguing
    with the machine is not a conversation anyone can win.
    """
    session = (
        db.query(models.ExamSession)
        .options(
            joinedload(models.ExamSession.exam),
            joinedload(models.ExamSession.result),
        )
        .filter(
            models.ExamSession.exam_id == exam_id,
            models.ExamSession.student_id == student.id,
        )
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="You have no sitting for this exam.")

    result = session.result
    if result is None or not result.is_published:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This result has not been published yet.",
        )

    exam_questions = (
        db.query(models.ExamQuestion)
        .options(
            joinedload(models.ExamQuestion.question).joinedload(models.Question.options)
        )
        .filter(models.ExamQuestion.exam_id == exam_id)
        .order_by(models.ExamQuestion.order_index.asc())
        .all()
    )
    answers = {
        answer.question_id: answer
        for answer in db.query(models.Answer)
        .filter(models.Answer.session_id == session.id)
        .all()
    }

    from ..scoring import marks_for

    cohort_results = (
        db.query(models.Result)
        .join(models.ExamSession, models.ExamSession.id == models.Result.session_id)
        .filter(
            models.ExamSession.exam_id == exam_id,
            models.Result.is_published.is_(True),
            models.Result.max_possible_score.isnot(None),
            models.Result.max_possible_score > 0,
        )
        .all()
    )
    cohort_percentages = [
        float(item.total_score or 0.0) * 100.0 / float(item.max_possible_score)
        for item in cohort_results
    ]
    score_percent = (
        float(result.total_score or 0.0) * 100.0 / float(result.max_possible_score)
        if result.max_possible_score
        else 0.0
    )
    cohort_size = len(cohort_percentages)
    percentile_rank = (
        100.0 * sum(value <= score_percent + 1e-9 for value in cohort_percentages) / cohort_size
        if cohort_size
        else 0.0
    )
    cohort_average = (
        sum(cohort_percentages) / cohort_size if cohort_size else score_percent
    )

    rows = []
    for exam_question in exam_questions:
        question = exam_question.question
        answer = answers.get(question.id)
        rows.append(
            schemas.StudentAnswerFeedbackOut(
                question_id=question.id,
                question_type=question.question_type,
                prompt=question.prompt,
                max_marks=marks_for(exam_question),
                final_score=answer.final_score if answer else None,
                selected_option_ids=answer.selected_option_ids if answer else None,
                text_answer=answer.text_answer if answer else None,
                image_answer_url=answer.image_answer_url if answer else None,
                image_annotation_notes=list(answer.image_annotation_notes or []) if answer else [],
                options=[
                    schemas.StudentOptionOut(id=o.id, text=o.text) for o in question.options
                ],
                correct_option_ids=[o.id for o in question.options if o.is_correct],
                model_answer=question.model_answer,
                examiner_comment=answer.examiner_comment if answer else None,
            )
        )

    return schemas.StudentResultFeedbackOut(
        exam_id=exam_id,
        exam_title=session.exam.title,
        subject=session.exam.subject,
        submitted_at=session.submitted_at,
        total_score=result.total_score,
        max_possible_score=result.max_possible_score,
        objective_score=result.objective_score,
        subjective_score=result.subjective_score,
        negative_marks_deducted=result.negative_marks_deducted,
        score_percent=round(score_percent, 1),
        percentile_rank=round(percentile_rank, 1),
        cohort_average_percent=round(cohort_average, 1),
        cohort_size=cohort_size,
        answers=rows,
    )
