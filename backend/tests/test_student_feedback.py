"""
A candidate reading their own marked paper.

The tests that matter are the refusals: another student's paper, an
unpublished result, and the AI's opinion. Each is a way the endpoint could
leak something it should not, and each is cheap to get wrong.
"""

import pytest

from app import models
from app.auth import hash_password
from app.submission import finalise_session
from tests.conftest import auth_headers


@pytest.fixture()
def published_sitting(client, db_session, seed_users, examiner_headers):
    """A two-question paper, sat, marked and published."""
    mcq = models.Question(
        subject="Computer Science",
        question_type=models.QuestionType.mcq,
        difficulty=models.Difficulty.easy,
        prompt="Which traversal visits the root first?",
        max_marks=2.0,
    )
    essay = models.Question(
        subject="Computer Science",
        question_type=models.QuestionType.short_answer,
        difficulty=models.Difficulty.medium,
        prompt="Define a binary search tree.",
        max_marks=4.0,
        model_answer="Left descendants smaller, right descendants larger.",
    )
    db_session.add_all([mcq, essay])
    db_session.commit()
    db_session.refresh(mcq)
    db_session.refresh(essay)

    for text, correct in (("Pre-order", True), ("In-order", False)):
        db_session.add(models.Option(question_id=mcq.id, text=text, is_correct=correct))
    db_session.commit()
    db_session.refresh(mcq)

    exam = models.Exam(
        title="Feedback Exam", subject="Computer Science", duration_minutes=30, is_published=True
    )
    db_session.add(exam)
    db_session.commit()
    db_session.refresh(exam)

    for i, q in enumerate((mcq, essay)):
        db_session.add(models.ExamQuestion(exam_id=exam.id, question_id=q.id, order_index=i))

    session = models.ExamSession(
        exam_id=exam.id,
        student_id=seed_users["student"].id,
        status=models.SessionStatus.in_progress,
    )
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    correct_option = [o.id for o in mcq.options if o.is_correct]
    db_session.add(
        models.Answer(session_id=session.id, question_id=mcq.id, selected_option_ids=correct_option)
    )
    db_session.add(
        models.Answer(
            session_id=session.id,
            question_id=essay.id,
            text_answer="A tree where left values are smaller and right values are larger.",
        )
    )
    db_session.commit()

    finalise_session(db_session, session)

    # The examiner settles the essay, then publishes.
    answer = (
        db_session.query(models.Answer)
        .filter(models.Answer.question_id == essay.id, models.Answer.session_id == session.id)
        .first()
    )
    client.put(
        f"/grading/answers/{answer.id}",
        json={"final_score": 3.0, "examiner_comment": "Right idea; say 'descendants', not 'values'."},
        headers=examiner_headers,
    )
    return {"exam": exam, "session": session, "mcq": mcq, "essay": essay}


def test_feedback_is_refused_until_the_result_is_published(client, published_sitting, student_headers):
    res = client.get(f"/dashboard/student/results/{published_sitting['exam'].id}", headers=student_headers)
    assert res.status_code == 409
    assert "not been published" in res.json()["detail"]


def test_a_published_result_returns_the_marked_paper(
    client, published_sitting, student_headers, examiner_headers
):
    client.post(
        f"/grading/results/{published_sitting['session'].id}/publish", headers=examiner_headers
    )

    res = client.get(f"/dashboard/student/results/{published_sitting['exam'].id}", headers=student_headers)
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["total_score"] == 5.0  # 2 objective + 3 the examiner gave
    assert body["score_percent"] == 83.3
    assert body["percentile_rank"] == 100.0
    assert body["cohort_average_percent"] == 83.3
    assert body["cohort_size"] == 1
    assert len(body["answers"]) == 2

    essay = next(a for a in body["answers"] if a["question_type"] == "short_answer")
    assert essay["final_score"] == 3.0
    assert "descendants" in essay["examiner_comment"]
    # The key is released only now, and only because the paper is over.
    mcq = next(a for a in body["answers"] if a["question_type"] == "mcq")
    assert mcq["correct_option_ids"]


def test_comparison_uses_only_published_results_from_the_same_exam(
    client, db_session, published_sitting, student_headers, examiner_headers
):
    client.post(
        f"/grading/results/{published_sitting['session'].id}/publish", headers=examiner_headers
    )

    other = models.User(
        email="cohort@test.io",
        name="Cohort Student",
        role=models.Role.student,
        hashed_password=hash_password("cohort123"),
    )
    db_session.add(other)
    db_session.commit()
    db_session.refresh(other)

    peer_session = models.ExamSession(
        exam_id=published_sitting["exam"].id,
        student_id=other.id,
        status=models.SessionStatus.submitted,
    )
    db_session.add(peer_session)
    db_session.commit()
    db_session.refresh(peer_session)
    db_session.add(
        models.Result(
            session_id=peer_session.id,
            total_score=6.0,
            max_possible_score=6.0,
            objective_score=2.0,
            subjective_score=4.0,
            pending_review_count=0,
            is_published=True,
        )
    )
    db_session.commit()

    res = client.get(
        f"/dashboard/student/results/{published_sitting['exam'].id}", headers=student_headers
    )
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["cohort_size"] == 2
    assert body["percentile_rank"] == 50.0
    assert body["cohort_average_percent"] == 91.7


def test_the_ai_suggestion_never_reaches_the_candidate(
    client, published_sitting, student_headers, examiner_headers
):
    """
    The mark belongs to the examiner. Showing a candidate what the model
    thought separately invites them to argue with the machine instead of the
    person who owns the decision — so the field does not exist on the schema.
    """
    client.post(
        f"/grading/results/{published_sitting['session'].id}/publish", headers=examiner_headers
    )

    res = client.get(f"/dashboard/student/results/{published_sitting['exam'].id}", headers=student_headers)
    payload = res.text

    assert "ai_score" not in payload
    assert "ai_feedback" not in payload
    assert "ai_confidence" not in payload


def test_a_student_cannot_read_another_students_paper(
    client, db_session, published_sitting, examiner_headers
):
    """
    The session is resolved from the signed-in user, so there is no id to
    tamper with — a second student asking for the same exam gets their own
    absence of a sitting, not someone else's marks.
    """
    client.post(
        f"/grading/results/{published_sitting['session'].id}/publish", headers=examiner_headers
    )

    other = models.User(
        email="other@test.io",
        name="Other Student",
        role=models.Role.student,
        hashed_password=hash_password("other123"),
    )
    db_session.add(other)
    db_session.commit()

    headers = auth_headers(client, "other@test.io", "other123")
    res = client.get(f"/dashboard/student/results/{published_sitting['exam'].id}", headers=headers)

    assert res.status_code == 404
    assert "no sitting" in res.json()["detail"]
