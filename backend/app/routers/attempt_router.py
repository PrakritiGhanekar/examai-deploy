"""
Granular in-sitting writes: one question at a time.

The batch save in exams_router stays — it is the right shape for a periodic
full-paper autosave and for recovering after a disconnect. These endpoints are
for the interactive path: an option click should be durable before the
candidate's finger leaves the mouse, and a 40-question paper should not
re-upload itself to record one radio button.

Every route is authenticated by the exam token, so a login token reaches none
of it, and every one re-checks the clock. A save arriving after the deadline is
refused here even though the scheduler has probably already submitted the
paper: the two must agree, and the cheap check is the one that runs first.
"""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from .. import answers as answer_rules
from .. import models, schemas
from ..auth import get_exam_session, utcnow
from ..database import get_db
from ..images import UploadRejected, delete_stored_images, store_answer_image
from ..paper import PaperGenerationError, generate_paper

router = APIRouter(prefix="/exams", tags=["attempt"])


# ---------------------------------------------------------------------------
# Shared checks
# ---------------------------------------------------------------------------

def _exam_or_404(db: Session, exam_id: int) -> models.Exam:
    exam = db.query(models.Exam).filter(models.Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return exam


def _seconds_remaining(exam: models.Exam, session: models.ExamSession) -> int:
    from ..scheduler import deadline_for

    deadline = deadline_for(exam, session)
    if deadline is None:
        return exam.duration_minutes * 60
    return max(0, int((deadline - utcnow()).total_seconds()))


def _assert_writable(exam: models.Exam, session: models.ExamSession) -> None:
    if session.started_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This exam has not been started. Fetch the paper first.",
        )
    if _seconds_remaining(exam, session) <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Time is up for this exam — no further answers can be saved.",
        )


def _question_on_paper(
    db: Session,
    exam: models.Exam,
    session: models.ExamSession,
    question_id: int,
) -> models.Question:
    """
    Resolve a question id against this candidate's own paper.

    Papers can be randomised per student, so "is this question in the bank" is
    the wrong check — it would let a candidate write answers to questions they
    were never shown, and, with a randomised paper, to questions someone else
    was shown.
    """
    try:
        paper = generate_paper(db, exam, session.student_id)
    except PaperGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    for question in paper:
        if question.id == question_id:
            return question

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=f"Question {question_id} is not on this student's paper.",
    )


# ---------------------------------------------------------------------------
# Per-question save
# ---------------------------------------------------------------------------

@router.put(
    "/{exam_id}/answers/{question_id}",
    response_model=schemas.SingleAnswerAck,
)
def save_single_answer(
    exam_id: int,
    question_id: int,
    payload: schemas.SingleAnswerSave,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    Save one answer. PUT rather than POST because it is an upsert of a known
    resource: the client can retry it after a dropped connection without
    wondering whether the first attempt landed.
    """
    exam = _exam_or_404(db, exam_id)
    _assert_writable(exam, session)
    question = _question_on_paper(db, exam, session, question_id)

    try:
        validated = answer_rules.validate_answer(
            question,
            selected_option_ids=payload.selected_option_ids,
            text_answer=payload.text_answer,
        )
    except answer_rules.AnswerRejected as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        )

    answer = answer_rules.get_or_create(db, session.id, question_id)
    answer_rules.apply(answer, validated)
    if payload.answer_language is not None:
        answer.answer_language = payload.answer_language
    if payload.is_flagged is not None:
        answer.is_flagged = payload.is_flagged
    db.commit()
    db.refresh(answer)

    return schemas.SingleAnswerAck(
        question_id=question_id,
        saved_at=utcnow(),
        seconds_remaining=_seconds_remaining(exam, session),
        word_count=answer.word_count,
        word_limit=question.word_limit,
        is_flagged=answer.is_flagged,
    )


@router.delete(
    "/{exam_id}/answers/{question_id}",
    response_model=schemas.SingleAnswerAck,
)
def clear_single_answer(
    exam_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    Clear a selection. A candidate who ticks an option on a negatively-marked
    paper and then thinks better of it needs a way back to "not attempted",
    which scores zero rather than a penalty.
    """
    exam = _exam_or_404(db, exam_id)
    _assert_writable(exam, session)
    _question_on_paper(db, exam, session, question_id)

    answer = (
        db.query(models.Answer)
        .filter(
            models.Answer.session_id == session.id,
            models.Answer.question_id == question_id,
        )
        .first()
    )
    if answer is not None:
        answer.selected_option_ids = None
        answer.text_answer = None
        answer.word_count = None
        db.commit()

    return schemas.SingleAnswerAck(
        question_id=question_id,
        saved_at=utcnow(),
        seconds_remaining=_seconds_remaining(exam, session),
        word_count=0,
        word_limit=None,
        is_flagged=answer.is_flagged if answer is not None else False,
    )


# ---------------------------------------------------------------------------
# Handwritten answer upload
# ---------------------------------------------------------------------------

@router.post(
    "/{exam_id}/answers/{question_id}/image",
    response_model=schemas.ImageAnswerOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_answer_image(
    exam_id: int,
    question_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    Accept a photo of a handwritten answer and store it with a thumbnail.

    OCR is deliberately not run here. Transcription takes seconds per page on a
    local engine, and a candidate with two minutes left should not be waiting
    on it to find out whether their upload succeeded. It runs at finalisation,
    where nobody is watching the spinner.
    """
    exam = _exam_or_404(db, exam_id)
    _assert_writable(exam, session)
    question = _question_on_paper(db, exam, session, question_id)

    if question.question_type != models.QuestionType.image_upload:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Question {question_id} does not accept an image answer.",
        )

    raw = await file.read()
    try:
        stored = store_answer_image(raw, session_id=session.id, question_id=question_id)
    except UploadRejected as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        )

    answer = answer_rules.get_or_create(db, session.id, question_id)
    previous_url = answer.image_answer_url
    previous_thumbnail_url = answer.image_thumbnail_url
    answer.image_answer_url = stored.url
    answer.image_thumbnail_url = stored.thumbnail_url
    # A replaced image invalidates any transcript of the old one.
    answer.ocr_text = None
    answer.ocr_confidence = None
    answer.ocr_engine = None
    db.commit()

    # Store and commit the replacement before removing the previous file. A
    # failed upload must never destroy the candidate's last good answer.
    delete_stored_images(previous_url, previous_thumbnail_url)

    return schemas.ImageAnswerOut(
        question_id=question_id,
        image_answer_url=stored.url,
        image_thumbnail_url=stored.thumbnail_url,
        width=stored.width,
        height=stored.height,
        byte_size=stored.byte_size,
        seconds_remaining=_seconds_remaining(exam, session),
    )


@router.delete(
    "/{exam_id}/answers/{question_id}/image",
    response_model=schemas.ImageAnswerDeleteOut,
)
def remove_answer_image(
    exam_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """Remove a handwritten upload while the sitting is still writable."""
    exam = _exam_or_404(db, exam_id)
    _assert_writable(exam, session)
    question = _question_on_paper(db, exam, session, question_id)
    if question.question_type != models.QuestionType.image_upload:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Question {question_id} does not accept an image answer.",
        )

    answer = (
        db.query(models.Answer)
        .filter(
            models.Answer.session_id == session.id,
            models.Answer.question_id == question_id,
        )
        .first()
    )
    if answer is None or not answer.image_answer_url:
        return schemas.ImageAnswerDeleteOut(
            question_id=question_id,
            removed=False,
            seconds_remaining=_seconds_remaining(exam, session),
        )

    original_url = answer.image_answer_url
    thumbnail_url = answer.image_thumbnail_url
    answer.image_answer_url = None
    answer.image_thumbnail_url = None
    answer.ocr_text = None
    answer.ocr_confidence = None
    answer.ocr_engine = None
    db.commit()
    delete_stored_images(original_url, thumbnail_url)

    return schemas.ImageAnswerDeleteOut(
        question_id=question_id,
        removed=True,
        seconds_remaining=_seconds_remaining(exam, session),
    )


# ---------------------------------------------------------------------------
# Consent
# ---------------------------------------------------------------------------

@router.post("/{exam_id}/proctoring-consent", response_model=schemas.ExamSessionOut)
def record_proctoring_consent(
    exam_id: int,
    payload: schemas.ProctorConsentIn,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    Record agreement to webcam monitoring, before the camera is opened.

    Withdrawing consent is not offered here as a toggle: on a proctored exam it
    would mean abandoning the sitting, which is a decision that belongs in the
    exit flow with its consequences spelled out, not behind a switch.
    """
    _exam_or_404(db, exam_id)
    if not payload.accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Proctoring consent is required to sit a monitored exam.",
        )

    if session.proctoring_consent_at is None:
        session.proctoring_consent_at = utcnow()
        db.commit()
        db.refresh(session)
    return session
