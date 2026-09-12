"""
Objective auto-evaluation: the key, negative marking, and the totals.

The cases that matter here are the ones where a plausible implementation gets
it wrong in a way that costs a candidate marks — a blank attracting a penalty,
partial credit rewarding a candidate for ticking every box, a re-score wiping
out marking an examiner had already done.
"""

import pytest

from app import models
from app.scoring import score_objective_answer, score_session


def _question(db, qtype, marks=4.0, negative=1.0, correct_indices=(0,), count=4):
    question = models.Question(
        subject="Data Structures",
        topic="Trees",
        question_type=qtype,
        difficulty=models.Difficulty.medium,
        prompt="Which of the following hold?",
        max_marks=marks,
        negative_marks=negative,
    )
    db.add(question)
    db.commit()
    db.refresh(question)

    for index in range(count):
        db.add(
            models.Option(
                question_id=question.id,
                text=f"Option {index}",
                is_correct=index in correct_indices,
            )
        )
    db.commit()
    db.refresh(question)
    return question


def _answer(db, question, option_ids=None, text=None):
    answer = models.Answer(
        session_id=1,
        question_id=question.id,
        selected_option_ids=option_ids,
        text_answer=text,
    )
    return answer


# ---------------------------------------------------------------------------
# Single-answer marking
# ---------------------------------------------------------------------------

def test_correct_mcq_scores_full_marks(db_session):
    question = _question(db_session, models.QuestionType.mcq)
    correct = [o.id for o in question.options if o.is_correct]

    outcome = score_objective_answer(
        question,
        _answer(db_session, question, correct),
        4.0,
        negative_marking_enabled=True,
        multi_select_scoring=models.MultiSelectScoring.all_or_nothing,
    )
    assert outcome.score == 4.0
    assert outcome.negative_applied == 0.0
    assert outcome.status == models.GradingStatus.auto_scored


def test_wrong_mcq_incurs_the_penalty(db_session):
    question = _question(db_session, models.QuestionType.mcq)
    wrong = [o.id for o in question.options if not o.is_correct][:1]

    outcome = score_objective_answer(
        question,
        _answer(db_session, question, wrong),
        4.0,
        negative_marking_enabled=True,
        multi_select_scoring=models.MultiSelectScoring.all_or_nothing,
    )
    assert outcome.score == -1.0
    assert outcome.negative_applied == 1.0


def test_penalty_is_not_applied_when_negative_marking_is_off(db_session):
    question = _question(db_session, models.QuestionType.mcq)
    wrong = [o.id for o in question.options if not o.is_correct][:1]

    outcome = score_objective_answer(
        question,
        _answer(db_session, question, wrong),
        4.0,
        negative_marking_enabled=False,
        multi_select_scoring=models.MultiSelectScoring.all_or_nothing,
    )
    assert outcome.score == 0.0


def test_blank_answer_never_attracts_a_penalty(db_session):
    """
    The case worth protecting: a candidate who leaves a question alone on a
    negatively-marked paper must score zero, not minus one. Penalising a
    non-attempt would make guessing strictly better than honesty.
    """
    question = _question(db_session, models.QuestionType.mcq)

    for empty in (None, _answer(db_session, question, []), _answer(db_session, question, None)):
        outcome = score_objective_answer(
            question,
            empty,
            4.0,
            negative_marking_enabled=True,
            multi_select_scoring=models.MultiSelectScoring.all_or_nothing,
        )
        assert outcome.score == 0.0
        assert outcome.status == models.GradingStatus.skipped


def test_multi_select_all_or_nothing_rejects_a_partial_answer(db_session):
    question = _question(
        db_session, models.QuestionType.multi_select, correct_indices=(0, 1)
    )
    one_of_two = [o.id for o in question.options if o.is_correct][:1]

    outcome = score_objective_answer(
        question,
        _answer(db_session, question, one_of_two),
        4.0,
        negative_marking_enabled=False,
        multi_select_scoring=models.MultiSelectScoring.all_or_nothing,
    )
    assert outcome.score == 0.0


def test_partial_credit_awards_the_proportion_found(db_session):
    question = _question(
        db_session, models.QuestionType.multi_select, correct_indices=(0, 1)
    )
    one_of_two = [o.id for o in question.options if o.is_correct][:1]

    outcome = score_objective_answer(
        question,
        _answer(db_session, question, one_of_two),
        4.0,
        negative_marking_enabled=False,
        multi_select_scoring=models.MultiSelectScoring.partial_credit,
    )
    assert outcome.score == 2.0


def test_partial_credit_cannot_be_farmed_by_selecting_everything(db_session):
    """
    Two right and two wrong nets to zero rather than to full marks. Without
    the subtraction, ticking every box would be the dominant strategy on every
    partial-credit paper.
    """
    question = _question(
        db_session, models.QuestionType.multi_select, correct_indices=(0, 1), count=4
    )
    everything = [o.id for o in question.options]

    outcome = score_objective_answer(
        question,
        _answer(db_session, question, everything),
        4.0,
        negative_marking_enabled=False,
        multi_select_scoring=models.MultiSelectScoring.partial_credit,
    )
    assert outcome.score == 0.0


# ---------------------------------------------------------------------------
# Whole-session marking
# ---------------------------------------------------------------------------

@pytest.fixture()
def sat_exam(db_session, seed_users):
    """An exam with one MCQ and one essay, sat and submitted by the student."""
    exam = models.Exam(
        title="Mid-term",
        subject="Data Structures",
        duration_minutes=60,
        negative_marking_enabled=True,
        is_published=True,
    )
    db_session.add(exam)
    db_session.commit()
    db_session.refresh(exam)

    mcq = _question(db_session, models.QuestionType.mcq, marks=4.0, negative=1.0)
    essay = models.Question(
        subject="Data Structures",
        question_type=models.QuestionType.long_answer,
        difficulty=models.Difficulty.hard,
        prompt="Explain AVL rotation.",
        max_marks=6.0,
        model_answer="A rotation restores the balance factor to within one.",
        key_concepts=["balance factor", "rotation", "height"],
    )
    db_session.add(essay)
    db_session.commit()
    db_session.refresh(essay)

    for index, question in enumerate((mcq, essay)):
        db_session.add(
            models.ExamQuestion(exam_id=exam.id, question_id=question.id, order_index=index)
        )

    session = models.ExamSession(
        exam_id=exam.id,
        student_id=seed_users["student"].id,
        status=models.SessionStatus.submitted,
    )
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)
    return {"exam": exam, "mcq": mcq, "essay": essay, "session": session}


def test_score_session_splits_objective_from_subjective(db_session, sat_exam):
    session = sat_exam["session"]
    correct = [o.id for o in sat_exam["mcq"].options if o.is_correct]
    db_session.add(
        models.Answer(
            session_id=session.id, question_id=sat_exam["mcq"].id, selected_option_ids=correct
        )
    )
    db_session.add(
        models.Answer(
            session_id=session.id,
            question_id=sat_exam["essay"].id,
            text_answer="The balance factor is restored by a rotation.",
        )
    )
    db_session.commit()

    result = score_session(db_session, session)

    assert result.objective_score == 4.0
    assert result.max_possible_score == 10.0
    # The essay is not scored here — it is queued for judgement.
    assert result.subjective_score == 0.0
    assert result.pending_review_count == 1
    assert result.total_score == 4.0


def test_score_session_queues_the_essay_with_a_reason(db_session, sat_exam):
    session = sat_exam["session"]
    db_session.add(
        models.Answer(
            session_id=session.id,
            question_id=sat_exam["essay"].id,
            text_answer="Rotations rebalance the tree.",
        )
    )
    db_session.commit()

    score_session(db_session, session)

    essay_answer = (
        db_session.query(models.Answer)
        .filter(models.Answer.question_id == sat_exam["essay"].id)
        .first()
    )
    assert essay_answer.grading_status == models.GradingStatus.pending
    assert essay_answer.review_reason == models.ReviewReason.subjective


def test_rescoring_preserves_marks_an_examiner_already_set(db_session, sat_exam):
    """
    Re-running the pipeline after a key correction must not discard human
    marking. An examiner who has been through fifty essays should not lose
    them because someone fixed an MCQ.
    """
    session = sat_exam["session"]
    db_session.add(
        models.Answer(
            session_id=session.id,
            question_id=sat_exam["essay"].id,
            text_answer="Rotations rebalance the tree.",
            final_score=5.0,
            grading_status=models.GradingStatus.human_reviewed,
        )
    )
    db_session.commit()

    result = score_session(db_session, session)

    essay_answer = (
        db_session.query(models.Answer)
        .filter(models.Answer.question_id == sat_exam["essay"].id)
        .first()
    )
    assert essay_answer.final_score == 5.0
    assert essay_answer.grading_status == models.GradingStatus.human_reviewed
    assert result.subjective_score == 5.0
    assert result.pending_review_count == 0


def test_score_session_is_idempotent(db_session, sat_exam):
    session = sat_exam["session"]
    correct = [o.id for o in sat_exam["mcq"].options if o.is_correct]
    db_session.add(
        models.Answer(
            session_id=session.id, question_id=sat_exam["mcq"].id, selected_option_ids=correct
        )
    )
    db_session.commit()

    first = score_session(db_session, session)
    first_total = first.total_score
    second = score_session(db_session, session)

    assert second.total_score == first_total
    assert second.id == first.id
