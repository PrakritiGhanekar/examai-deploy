"""
Objective auto-evaluation.

Everything a machine can settle without judgement happens here, synchronously,
the moment a paper is handed in: option-based questions are compared against
the key, negative marking is applied, and a Result row is written. Answers
needing judgement are not scored here — they are stamped with a review reason
and left for the LLM pass and then an examiner.

The split matters. A candidate should see their MCQ total immediately; they
should never see a subjective mark that no human has agreed to.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from sqlalchemy.orm import Session, joinedload

from . import models
from .auth import utcnow

# Question types a key can settle outright.
OBJECTIVE_TYPES = (models.QuestionType.mcq, models.QuestionType.multi_select)

# Question types that always end up in front of a person.
SUBJECTIVE_TYPES = (
    models.QuestionType.short_answer,
    models.QuestionType.long_answer,
    models.QuestionType.image_upload,
)


@dataclass
class QuestionScore:
    """The outcome of marking one answer, before it is written back."""

    question_id: int
    score: float
    max_marks: float
    negative_applied: float
    status: models.GradingStatus
    review_reason: Optional[models.ReviewReason] = None


def marks_for(exam_question: models.ExamQuestion) -> float:
    """
    What this question is worth in this exam. marks_override lets the same
    bank question be worth 1 mark in a quiz and 5 in a final.
    """
    if exam_question.marks_override is not None:
        return float(exam_question.marks_override)
    return float(exam_question.question.max_marks or 0.0)


def _correct_option_ids(question: models.Question) -> set:
    return {option.id for option in question.options if option.is_correct}


def _is_blank(answer: Optional[models.Answer]) -> bool:
    """
    A question the candidate never touched. Distinguished from a wrong answer
    because a blank must never attract a negative mark — penalising
    non-attempts would punish honesty about not knowing.
    """
    if answer is None:
        return True
    if answer.selected_option_ids:
        return False
    if answer.text_answer and answer.text_answer.strip():
        return False
    if answer.image_answer_url:
        return False
    return True


def score_objective_answer(
    question: models.Question,
    answer: Optional[models.Answer],
    max_marks: float,
    negative_marking_enabled: bool,
    multi_select_scoring: models.MultiSelectScoring,
) -> QuestionScore:
    """
    Mark one option-based answer against the key.

    Returns the score including any penalty, never below the penalty itself —
    a wrong answer costs its negative_marks and no more, so one bad guess
    cannot eat marks earned elsewhere beyond the configured deduction.
    """
    if _is_blank(answer):
        return QuestionScore(
            question_id=question.id,
            score=0.0,
            max_marks=max_marks,
            negative_applied=0.0,
            status=models.GradingStatus.skipped,
        )

    correct = _correct_option_ids(question)
    selected = set(answer.selected_option_ids or [])
    penalty = float(question.negative_marks or 0.0) if negative_marking_enabled else 0.0

    if question.question_type == models.QuestionType.mcq:
        earned = max_marks if selected == correct else -penalty

    elif multi_select_scoring == models.MultiSelectScoring.partial_credit and correct:
        # (hits - misses) / |correct|, floored at zero so ticking every box
        # scores nothing rather than scoring full marks.
        hits = len(selected & correct)
        wrong = len(selected - correct)
        fraction = max(0.0, (hits - wrong) / len(correct))
        earned = round(max_marks * fraction, 2)
        # A partially right answer is not a wrong answer; the penalty only
        # applies when nothing correct was selected at all.
        if fraction == 0.0:
            earned = -penalty

    else:
        earned = max_marks if selected == correct else -penalty

    return QuestionScore(
        question_id=question.id,
        score=float(earned),
        max_marks=max_marks,
        negative_applied=float(penalty) if earned < 0 else 0.0,
        status=models.GradingStatus.auto_scored,
    )


def _review_reason(
    question: models.Question,
    answer: Optional[models.Answer],
) -> models.ReviewReason:
    if question.question_type == models.QuestionType.image_upload:
        return models.ReviewReason.handwritten
    return models.ReviewReason.subjective


def score_session(db: Session, session: models.ExamSession) -> models.Result:
    """
    Mark everything markable in one sitting and write the Result.

    Idempotent: re-running recomputes from the answers and the key rather than
    accumulating, so a re-score after an examiner edits a question's key is
    safe. Subjective answers that an examiner has already settled keep their
    final_score — a re-score must not silently discard human marking.
    """
    exam = session.exam
    exam_questions = (
        db.query(models.ExamQuestion)
        .options(joinedload(models.ExamQuestion.question).joinedload(models.Question.options))
        .filter(models.ExamQuestion.exam_id == session.exam_id)
        .all()
    )
    by_question = {eq.question_id: eq for eq in exam_questions}

    answers = {
        answer.question_id: answer
        for answer in db.query(models.Answer).filter(models.Answer.session_id == session.id).all()
    }

    objective_total = 0.0
    subjective_total = 0.0
    deducted = 0.0
    max_possible = 0.0
    pending = 0

    for question_id, exam_question in by_question.items():
        question = exam_question.question
        max_marks = marks_for(exam_question)
        max_possible += max_marks
        answer = answers.get(question_id)

        if question.question_type in OBJECTIVE_TYPES:
            outcome = score_objective_answer(
                question,
                answer,
                max_marks,
                exam.negative_marking_enabled,
                exam.multi_select_scoring,
            )
            objective_total += outcome.score
            deducted += outcome.negative_applied

            # A blank objective answer still gets a row, so the review UI can
            # show "not attempted" rather than an absence it has to guess at.
            if answer is None:
                answer = models.Answer(session_id=session.id, question_id=question_id)
                db.add(answer)
            answer.final_score = outcome.score
            answer.grading_status = outcome.status
            answer.review_reason = None
            answer.graded_at = utcnow()
            continue

        # --- subjective ---
        if _is_blank(answer):
            if answer is None:
                answer = models.Answer(session_id=session.id, question_id=question_id)
                db.add(answer)
            answer.final_score = 0.0
            answer.grading_status = models.GradingStatus.skipped
            answer.review_reason = None
            answer.graded_at = utcnow()
            continue

        if answer.grading_status == models.GradingStatus.human_reviewed and answer.final_score is not None:
            # Already settled by a person; leave it exactly as it is.
            subjective_total += float(answer.final_score)
            continue

        answer.grading_status = models.GradingStatus.pending
        answer.review_reason = _review_reason(question, answer)
        pending += 1

    result = session.result
    if result is None:
        result = models.Result(session_id=session.id)
        db.add(result)

    result.objective_score = round(objective_total, 2)
    result.subjective_score = round(subjective_total, 2)
    result.negative_marks_deducted = round(deducted, 2)
    result.total_score = round(objective_total + subjective_total, 2)
    result.max_possible_score = round(max_possible, 2)
    result.pending_review_count = pending
    result.auto_scored_at = utcnow()

    db.commit()
    db.refresh(result)
    return result


def recompute_totals(db: Session, session: models.ExamSession) -> models.Result:
    """
    Re-add the marks after an examiner changes one. Cheaper and safer than a
    full re-score: it trusts the per-answer final_score values already on the
    rows and only rebuilds the aggregate.
    """
    result = session.result
    if result is None:
        return score_session(db, session)

    answers = db.query(models.Answer).filter(models.Answer.session_id == session.id).all()
    by_question = {
        eq.question_id: eq
        for eq in db.query(models.ExamQuestion)
        .options(joinedload(models.ExamQuestion.question))
        .filter(models.ExamQuestion.exam_id == session.exam_id)
        .all()
    }

    objective = 0.0
    subjective = 0.0
    pending = 0

    for answer in answers:
        exam_question = by_question.get(answer.question_id)
        if exam_question is None:
            continue
        question_type = exam_question.question.question_type
        score = float(answer.final_score or 0.0)
        if question_type in OBJECTIVE_TYPES:
            objective += score
        else:
            subjective += score
            if answer.grading_status in (
                models.GradingStatus.pending,
                models.GradingStatus.ai_suggested,
            ):
                pending += 1

    result.objective_score = round(objective, 2)
    result.subjective_score = round(subjective, 2)
    result.total_score = round(objective + subjective, 2)
    result.pending_review_count = pending
    db.commit()
    db.refresh(result)
    return result
