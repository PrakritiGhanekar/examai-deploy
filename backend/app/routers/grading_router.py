"""
The examiner's side of marking: the review queue, overrides, and publication.

The rule the whole module is built around is that an AI score is a suggestion
and a final score is a decision. Nothing here lets a suggestion become a mark
without an examiner acting, and publication is refused while any answer on a
paper is still waiting for one. The bulk-accept endpoint is the pressure point
for that rule, so it carries its own confidence floor: accepting fifty
suggestions at once is a reasonable thing to want after spot-checking them,
waving through the ones the model flagged as uncertain is not.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, case
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..auth import get_current_user, require_role, utcnow
from ..database import get_db
from ..scoring import marks_for, recompute_totals

router = APIRouter(
    prefix="/grading",
    tags=["grading"],
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)

# Statuses that mean "an examiner still has to look at this".
OPEN_STATUSES = (models.GradingStatus.pending, models.GradingStatus.ai_suggested)


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------

def _exam_question(db: Session, exam_id: int, question_id: int) -> Optional[models.ExamQuestion]:
    return (
        db.query(models.ExamQuestion)
        .options(joinedload(models.ExamQuestion.question))
        .filter(
            models.ExamQuestion.exam_id == exam_id,
            models.ExamQuestion.question_id == question_id,
        )
        .first()
    )


def _requires_manual_review(answer: models.Answer) -> bool:
    session = answer.session
    exam = session.exam
    return bool(
        answer.question.question_type == models.QuestionType.image_upload
        or answer.review_reason in (
            models.ReviewReason.handwritten,
            models.ReviewReason.ocr_failed,
            models.ReviewReason.low_confidence,
            models.ReviewReason.flagged_session,
        )
        or (exam and session.suspicion_score >= (exam.review_suspicion_threshold or 100))
    )


def _to_review(db: Session, answer: models.Answer) -> schemas.AnswerReviewOut:
    session = answer.session
    exam = session.exam
    question = answer.question
    exam_question = _exam_question(db, exam.id, question.id)

    breakdown = answer.ai_concept_breakdown or {}

    return schemas.AnswerReviewOut(
        answer_id=answer.id,
        session_id=session.id,
        question_id=question.id,
        student_id=session.student_id,
        student_name=session.student.name if session.student else "Unknown",
        exam_id=exam.id,
        exam_title=exam.title,
        question_type=question.question_type,
        prompt=question.prompt,
        model_answer=question.model_answer,
        key_concepts=list(question.key_concepts or []),
        max_marks=marks_for(exam_question) if exam_question else float(question.max_marks or 0.0),
        text_answer=answer.text_answer,
        answer_language=answer.answer_language,
        word_count=answer.word_count,
        image_answer_url=answer.image_answer_url,
        image_thumbnail_url=answer.image_thumbnail_url,
        image_annotations=list(answer.image_annotations or []),
        image_annotation_notes=list(answer.image_annotation_notes or []),
        ocr_text=answer.ocr_text,
        ocr_confidence=answer.ocr_confidence,
        ocr_engine=answer.ocr_engine,
        ai_score=answer.ai_score,
        ai_feedback=answer.ai_feedback,
        ai_confidence=answer.ai_confidence,
        ai_model=answer.ai_model,
        ai_concept_breakdown=schemas.ConceptBreakdownOut(
            matched=list(breakdown.get("matched", [])),
            missed=list(breakdown.get("missed", [])),
        )
        if breakdown
        else None,
        grading_status=answer.grading_status,
        review_reason=answer.review_reason,
        final_score=answer.final_score,
        examiner_comment=answer.examiner_comment,
        score_was_overridden=answer.score_was_overridden,
        requires_manual_review=_requires_manual_review(answer),
        suspicion_score=session.suspicion_score or 0,
    )


# ---------------------------------------------------------------------------
# The queue
# ---------------------------------------------------------------------------

@router.get("/queue", response_model=schemas.PaginatedSessionQueue)
def get_review_queue(
    db: Session = Depends(get_db),
    examiner: models.User = Depends(require_role("Admin", "Examiner")),
    exam_id: Optional[int] = Query(None),
    include_reviewed: bool = Query(False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    # Aggregate answer counts before loading the ORM session and its related
    # student/exam. PostgreSQL requires every selected column in an aggregate
    # query to be grouped; eager-loading those relationships in the old query
    # added their columns to SELECT and made the production query invalid.
    pending_count = func.sum(
        case((models.Answer.grading_status.in_(OPEN_STATUSES), 1), else_=0)
    )
    answer_counts = db.query(
        models.Answer.session_id.label("session_id"),
        func.count(models.Answer.id).label("total_answers"),
        pending_count.label("pending_answers"),
    ).group_by(models.Answer.session_id)

    if not include_reviewed:
        answer_counts = answer_counts.having(pending_count > 0)

    answer_counts = answer_counts.subquery()

    query = (
        db.query(
            models.ExamSession,
            answer_counts.c.total_answers,
            answer_counts.c.pending_answers,
        )
        .join(answer_counts, answer_counts.c.session_id == models.ExamSession.id)
        .options(
            joinedload(models.ExamSession.student),
            joinedload(models.ExamSession.exam),
        )
        .filter(
            models.ExamSession.status.in_(
                (models.SessionStatus.submitted, models.SessionStatus.terminated)
            )
        )
    )

    if exam_id is not None:
        query = query.filter(models.ExamSession.exam_id == exam_id)

    total = query.count()

    items = (
        query.order_by(
            models.ExamSession.suspicion_score.desc(),
            models.ExamSession.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    out_items = []
    for session, total_answers, pending_answers in items:
        out_items.append(
            schemas.SessionReviewQueueItem(
                session_id=session.id,
                student_id=session.student.id,
                student_name=session.student.name,
                exam_id=session.exam.id,
                exam_title=session.exam.title,
                suspicion_score=session.suspicion_score,
                pending_answers=pending_answers or 0,
                total_answers=total_answers or 0,
                submitted_at=session.submitted_at,
            )
        )

    return schemas.PaginatedSessionQueue(
        total=total,
        page=page,
        page_size=page_size,
        items=out_items,
    )


@router.get("/sessions/{session_id}/answers", response_model=schemas.SessionAnswersOut)
def get_session_for_review(session_id: int, db: Session = Depends(get_db), examiner: models.User = Depends(require_role("Admin", "Examiner"))):
    session = (
        db.query(models.ExamSession)
        .options(
            joinedload(models.ExamSession.student),
            joinedload(models.ExamSession.exam),
            joinedload(models.ExamSession.proctor_events),
        )
        .filter(models.ExamSession.id == session_id)
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")

    answers = (
        db.query(models.Answer)
        .join(
            models.ExamQuestion,
            (models.ExamQuestion.exam_id == session.exam_id)
            & (models.ExamQuestion.question_id == models.Answer.question_id),
        )
        .options(
            joinedload(models.Answer.session).joinedload(models.ExamSession.student),
            joinedload(models.Answer.session).joinedload(models.ExamSession.exam),
            joinedload(models.Answer.question),
        )
        .filter(models.Answer.session_id == session_id)
        .order_by(models.ExamQuestion.order_index.asc())
        .all()
    )

    return schemas.SessionAnswersOut(
        session_id=session.id,
        student_id=session.student.id,
        student_name=session.student.name,
        exam_title=session.exam.title,
        suspicion_score=session.suspicion_score,
        submitted_at=session.submitted_at,
        proctor_events=sorted(session.proctor_events, key=lambda event: event.occurred_at),
        answers=[_to_review(db, answer) for answer in answers],
    )

@router.get("/answers/{answer_id}", response_model=schemas.AnswerReviewOut)
def get_answer_for_review(answer_id: int, db: Session = Depends(get_db)):
    answer = (
        db.query(models.Answer)
        .options(
            joinedload(models.Answer.session).joinedload(models.ExamSession.student),
            joinedload(models.Answer.session).joinedload(models.ExamSession.exam),
            joinedload(models.Answer.question),
        )
        .filter(models.Answer.id == answer_id)
        .first()
    )
    if answer is None:
        raise HTTPException(status_code=404, detail="Answer not found.")
    return _to_review(db, answer)


# ---------------------------------------------------------------------------
# Marking
# ---------------------------------------------------------------------------

@router.put("/answers/{answer_id}", response_model=schemas.AnswerReviewOut)
def set_final_score(
    answer_id: int,
    payload: schemas.GradeOverrideIn,
    db: Session = Depends(get_db),
    examiner: models.User = Depends(get_current_user),
):
    """
    Settle one answer.

    The score is checked against what the question is worth *in this exam*,
    which is not always the bank question's max_marks — marks_override exists
    precisely so the same question can be worth more in a final than in a quiz,
    and validating against the wrong ceiling would reject a legitimate mark.
    """
    answer = (
        db.query(models.Answer)
        .options(
            joinedload(models.Answer.session).joinedload(models.ExamSession.exam),
            joinedload(models.Answer.question),
        )
        .filter(models.Answer.id == answer_id)
        .first()
    )
    if answer is None:
        raise HTTPException(status_code=404, detail="Answer not found.")

    session = answer.session
    if session.result is not None and session.result.is_published:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This result is published. Unpublish it before changing marks.",
        )

    exam_question = _exam_question(db, session.exam_id, answer.question_id)
    max_marks = marks_for(exam_question) if exam_question else float(answer.question.max_marks or 0.0)

    if payload.final_score > max_marks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Score {payload.final_score} exceeds the {max_marks} marks this question carries.",
        )

    answer.final_score = payload.final_score
    answer.examiner_comment = payload.examiner_comment
    answer.grading_status = models.GradingStatus.human_reviewed
    answer.review_reason = None
    answer.graded_by = examiner.id
    answer.graded_at = utcnow()
    db.commit()

    recompute_totals(db, session)
    db.refresh(answer)
    return _to_review(db, answer)


@router.put(
    "/answers/{answer_id}/annotations",
    response_model=schemas.ImageAnnotationsOut,
)
def save_image_annotations(
    answer_id: int,
    payload: schemas.ImageAnnotationsIn,
    db: Session = Depends(get_db),
):
    answer = (
        db.query(models.Answer)
        .options(joinedload(models.Answer.session).joinedload(models.ExamSession.result))
        .filter(models.Answer.id == answer_id)
        .first()
    )
    if answer is None:
        raise HTTPException(status_code=404, detail="Answer not found.")
    if not answer.image_answer_url:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This answer has no uploaded image to annotate.",
        )
    if answer.session.result is not None and answer.session.result.is_published:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This result is published. Unpublish it before changing annotations.",
        )

    answer.image_annotations = [stroke.model_dump() for stroke in payload.strokes]
    answer.image_annotation_notes = [note.model_dump() for note in payload.notes]
    db.commit()
    return schemas.ImageAnnotationsOut(
        answer_id=answer.id,
        strokes=payload.strokes,
        notes=payload.notes,
    )


@router.post("/bulk-accept", response_model=schemas.BulkAcceptOut)
def bulk_accept_ai_scores(
    payload: schemas.BulkAcceptIn,
    db: Session = Depends(get_db),
    examiner: models.User = Depends(get_current_user),
):
    """
    Accept the AI's suggestion on a set of answers.

    Answers below the confidence floor are returned untouched in
    skipped_low_confidence rather than silently dropped, so the UI can say
    which ones still need opening instead of leaving the examiner to notice
    the queue did not empty.
    """
    answers = (
        db.query(models.Answer)
        .options(
            joinedload(models.Answer.question),
            joinedload(models.Answer.session).joinedload(models.ExamSession.exam),
            joinedload(models.Answer.session).joinedload(models.ExamSession.result),
        )
        .filter(
            models.Answer.id.in_(payload.answer_ids),
            models.Answer.grading_status == models.GradingStatus.ai_suggested,
        )
        .all()
    )

    accepted = 0
    skipped: List[int] = []
    manual_review: List[int] = []
    touched_sessions = set()

    for answer in answers:
        if _requires_manual_review(answer):
            manual_review.append(answer.id)
            continue
        if answer.ai_score is None:
            skipped.append(answer.id)
            continue
        if abs(answer.ai_score * 2 - round(answer.ai_score * 2)) > 1e-9:
            # An old or external suggestion may not follow the examiner's
            # half-mark scale. Never let bulk acceptance bypass the same rule
            # enforced by GradeOverrideIn.
            skipped.append(answer.id)
            continue
        if (answer.ai_confidence or 0.0) < payload.min_confidence:
            skipped.append(answer.id)
            continue
        if answer.session.result is not None and answer.session.result.is_published:
            skipped.append(answer.id)
            continue

        answer.final_score = answer.ai_score
        answer.grading_status = models.GradingStatus.human_reviewed
        answer.review_reason = None
        answer.graded_by = examiner.id
        answer.graded_at = utcnow()
        accepted += 1
        touched_sessions.add(answer.session)

    db.commit()
    for session in touched_sessions:
        recompute_totals(db, session)

    return schemas.BulkAcceptOut(
        accepted=accepted,
        skipped_low_confidence=skipped,
        skipped_manual_review=manual_review,
    )


@router.post("/sessions/{session_id}/regrade", response_model=schemas.ResultOut)
def regrade_session(session_id: int, db: Session = Depends(get_db)):
    """
    Re-run the marking pipeline over one sitting, for after a key was corrected.

    Answers an examiner has already settled keep their marks — score_session
    is explicit about that — so this fixes the objective pass and re-suggests
    the untouched subjective ones without discarding anyone's work.
    """
    session = _session_or_404(db, session_id)
    if session.result is not None and session.result.is_published:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This result is published. Unpublish it before regrading.",
        )

    from ..submission import finalise_session

    finalise_session(db, session, auto=session.auto_submitted)
    db.refresh(session)
    return _to_result(session)


# ---------------------------------------------------------------------------
# Results and publication
# ---------------------------------------------------------------------------

def _session_or_404(db: Session, session_id: int) -> models.ExamSession:
    session = (
        db.query(models.ExamSession)
        .options(
            joinedload(models.ExamSession.student),
            joinedload(models.ExamSession.exam),
            joinedload(models.ExamSession.result),
        )
        .filter(models.ExamSession.id == session_id)
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session


def _to_result(session: models.ExamSession) -> schemas.ResultOut:
    result = session.result
    return schemas.ResultOut(
        session_id=session.id,
        student_id=session.student_id,
        student_name=session.student.name if session.student else "Unknown",
        exam_id=session.exam_id,
        exam_title=session.exam.title if session.exam else "",
        total_score=result.total_score if result else None,
        max_possible_score=result.max_possible_score if result else None,
        objective_score=result.objective_score if result else None,
        subjective_score=result.subjective_score if result else None,
        negative_marks_deducted=result.negative_marks_deducted if result else 0.0,
        pending_review_count=result.pending_review_count if result else 0,
        is_published=result.is_published if result else False,
        published_at=result.published_at if result else None,
        suspicion_score=session.suspicion_score or 0,
        auto_submitted=bool(session.auto_submitted),
        submitted_at=session.submitted_at,
    )


@router.get("/results", response_model=schemas.PaginatedResults)
def list_results(
    db: Session = Depends(get_db),
    exam_id: Optional[int] = None,
    published: Optional[bool] = None,
    flagged_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    query = (
        db.query(models.ExamSession)
        .options(
            joinedload(models.ExamSession.student),
            joinedload(models.ExamSession.exam),
            joinedload(models.ExamSession.result),
        )
        # Terminated counts as finished. A sitting the proctoring engine
        # ended has been marked and has a result, and is the one an examiner
        # most needs to see — excluding it hid exactly the flagged papers.
        .filter(
            models.ExamSession.status.in_(
                (models.SessionStatus.submitted, models.SessionStatus.terminated)
            )
        )
    )

    if exam_id is not None:
        query = query.filter(models.ExamSession.exam_id == exam_id)
    if flagged_only:
        query = query.filter(models.ExamSession.suspicion_score > 0)
    if published is not None:
        query = query.join(models.Result, models.Result.session_id == models.ExamSession.id).filter(
            models.Result.is_published == published
        )

    total = query.count()
    sessions = (
        query.order_by(models.ExamSession.submitted_at.desc().nullslast())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return schemas.PaginatedResults(
        total=total,
        page=page,
        page_size=page_size,
        items=[_to_result(session) for session in sessions],
    )


@router.post("/results/{session_id}/publish", response_model=schemas.ResultOut)
def publish_result(session_id: int, db: Session = Depends(get_db)):
    """
    Release one result to the candidate.

    Refused while anything on the paper is still an AI suggestion. This is the
    single check that makes the "no mark without a human" rule real rather than
    a convention — every other path into a final score goes through an examiner
    endpoint, and this is the one that stops a partly-marked paper escaping.
    """
    session = _session_or_404(db, session_id)
    result = session.result
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This sitting has not been marked yet.",
        )

    outstanding = (
        db.query(models.Answer)
        .filter(
            models.Answer.session_id == session.id,
            models.Answer.grading_status.in_(OPEN_STATUSES),
        )
        .count()
    )
    if outstanding:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{outstanding} answer(s) still awaiting examiner review.",
        )

    recompute_totals(db, session)
    result.is_published = True
    result.published_at = utcnow()
    db.commit()
    db.refresh(session)
    return _to_result(session)


@router.post("/results/{session_id}/unpublish", response_model=schemas.ResultOut)
def unpublish_result(session_id: int, db: Session = Depends(get_db)):
    """
    Pull a result back, for when a key turns out to have been wrong.

    Not a silent operation from the candidate's side — they may already have
    seen the mark — but the alternative is leaving a score everyone knows is
    wrong on display because the schema made it irreversible.
    """
    session = _session_or_404(db, session_id)
    if session.result is None:
        raise HTTPException(status_code=404, detail="No result for this sitting.")

    session.result.is_published = False
    session.result.published_at = None
    db.commit()
    db.refresh(session)
    return _to_result(session)
