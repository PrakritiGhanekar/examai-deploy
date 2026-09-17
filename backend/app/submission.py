"""
Finalising a sitting.

One function owns what "handing the paper in" means, and both the candidate
pressing Submit and the scheduler running out of clock go through it. Keeping
a single path is what guarantees an auto-submitted paper is marked exactly like
a manually submitted one — the only difference recorded is the auto_submitted
flag, which is a fact about the sitting, not about the marking.

Order matters: OCR first, because the LLM grader reads its output for
handwritten answers; then objective scoring, which is cheap and settles most
of the paper; then the subjective pass, which is the slow, failure-prone step
and is therefore last, where a failure leaves everything before it intact.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from . import models
from .auth import utcnow

logger = logging.getLogger(__name__)


@dataclass
class FinalisationReport:
    session_id: int
    auto_submitted: bool
    images_read: int
    ai_suggestions: int
    total_score: Optional[float]
    pending_review: int
    held_for_proctoring: bool


def finalise_session(
    db: Session,
    session: models.ExamSession,
    *,
    auto: bool = False,
    terminate: bool = False,
    run_ocr: bool = True,
    run_llm: bool = True,
) -> FinalisationReport:
    """
    Mark the sitting finished and run the full marking pipeline.

    `terminate` records the sitting as force-ended by proctoring rather than
    handed in. The paper is still marked either way — the candidate's answers
    are their answers, and withholding a mark would be a second punishment
    decided by a detector rather than by a person. The status is what tells an
    examiner to read the proctoring log before trusting the result.

    Safe to call on an already-finished session: the status write is
    idempotent and every stage below recomputes rather than accumulates, so a
    retried scheduler job cannot double-score a paper.
    """
    if session.status not in (models.SessionStatus.submitted, models.SessionStatus.terminated):
        session.status = (
            models.SessionStatus.terminated if terminate else models.SessionStatus.submitted
        )
        session.submitted_at = utcnow()
        session.auto_submitted = auto
        # The sitting is over; no socket should still own it.
        session.active_connection_id = None
        db.commit()

    images_read = 0
    if run_ocr:
        from .ocr import run_ocr_for_session

        try:
            images_read = run_ocr_for_session(db, session)
        except Exception:  # noqa: BLE001 - a failed transcription must not block marking
            logger.exception("OCR stage failed for session %s", session.id)

    from .scoring import score_session

    result = score_session(db, session)

    suggestions = 0
    if run_llm:
        from .llm_grading import grade_session_subjective

        try:
            suggestions = grade_session_subjective(db, session)
        except Exception:  # noqa: BLE001 - the queue still works without suggestions
            logger.exception("Subjective grading stage failed for session %s", session.id)

    # A sitting the proctoring engine flagged does not get to publish itself,
    # even if every answer on it was objective and scored automatically.
    exam = session.exam
    held = bool(
        exam
        and session.suspicion_score >= (exam.review_suspicion_threshold or 100)
    )
    if held:
        flagged = (
            db.query(models.Answer)
            .filter(
                models.Answer.session_id == session.id,
                models.Answer.grading_status == models.GradingStatus.auto_scored,
            )
            .first()
        )
        if flagged is not None and flagged.review_reason is None:
            flagged.review_reason = models.ReviewReason.flagged_session
            db.commit()

    db.refresh(result)
    return FinalisationReport(
        session_id=session.id,
        auto_submitted=session.auto_submitted,
        images_read=images_read,
        ai_suggestions=suggestions,
        total_score=result.total_score,
        pending_review=result.pending_review_count,
        held_for_proctoring=held,
    )
