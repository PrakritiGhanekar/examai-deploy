"""
The marking pipeline end to end, and the rule that holds it together: an AI
score is a suggestion and only an examiner produces a mark.

Most of these tests are about what the system refuses to do — publish a
half-marked paper, accept a suggestion the model flagged as uncertain, let a
score exceed what the question is worth.
"""

import json

import httpx
import pytest

from app import models
from app.llm_grading import HeuristicGrader, OpenAIGrader, grade_session_subjective
from app.submission import finalise_session
from tests.conftest import auth_headers


@pytest.fixture()
def marked_sitting(db_session, seed_users):
    """A submitted paper with one MCQ answered correctly and one essay written."""
    exam = models.Exam(
        title="Networks Final",
        subject="Networks",
        duration_minutes=60,
        negative_marking_enabled=False,
        review_suspicion_threshold=40,
        is_published=True,
    )
    db_session.add(exam)
    db_session.commit()
    db_session.refresh(exam)

    mcq = models.Question(
        subject="Networks",
        question_type=models.QuestionType.mcq,
        difficulty=models.Difficulty.easy,
        prompt="Which layer does TCP sit at?",
        max_marks=2.0,
    )
    essay = models.Question(
        subject="Networks",
        question_type=models.QuestionType.long_answer,
        difficulty=models.Difficulty.hard,
        prompt="Explain the TCP three-way handshake.",
        max_marks=8.0,
        model_answer="SYN, SYN-ACK and ACK establish sequence numbers on both sides.",
        key_concepts=["SYN", "SYN-ACK", "ACK", "sequence numbers"],
    )
    db_session.add_all([mcq, essay])
    db_session.commit()
    db_session.refresh(mcq)
    db_session.refresh(essay)

    for index, correct in enumerate((True, False, False, False)):
        db_session.add(
            models.Option(question_id=mcq.id, text=f"Layer {index}", is_correct=correct)
        )
    db_session.commit()
    db_session.refresh(mcq)

    for index, question in enumerate((mcq, essay)):
        db_session.add(
            models.ExamQuestion(exam_id=exam.id, question_id=question.id, order_index=index)
        )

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
            text_answer="The client sends SYN, the server replies SYN-ACK, the client sends ACK. "
            "This agrees the sequence numbers used by both sides.",
        )
    )
    db_session.commit()

    return {"exam": exam, "mcq": mcq, "essay": essay, "session": session}


# ---------------------------------------------------------------------------
# The grader
# ---------------------------------------------------------------------------

def test_heuristic_grader_reports_matched_and_missed_concepts():
    suggestion = HeuristicGrader().grade(
        prompt="Explain the handshake.",
        model_answer="SYN, SYN-ACK, ACK.",
        key_concepts=["SYN", "SYN-ACK", "ACK", "sequence numbers"],
        student_answer="The client sends SYN and the server replies SYN-ACK, then ACK.",
        max_marks=8.0,
    )
    assert "sequence numbers" in suggestion.concepts_missed
    assert 0 < suggestion.score < 8.0
    assert suggestion.concepts_matched


def test_a_grader_cannot_award_more_than_the_question_is_worth():
    """
    A model returning 12 out of 8 is not given the benefit of the doubt; the
    examiner should never be shown an impossible number to accept.
    """
    from app.llm_grading import GradeSuggestion

    clamped = GradeSuggestion(score=12.0, justification="", confidence=2.0).clamped(8.0)
    assert clamped.score == 8.0
    assert clamped.confidence == 1.0


def test_openai_grader_requests_strict_structured_output_without_storage():
    def respond(request):
        payload = json.loads(request.content)
        assert request.url.path == "/v1/responses"
        assert payload["store"] is False
        assert payload["text"]["format"]["type"] == "json_schema"
        assert payload["text"]["format"]["strict"] is True
        assert payload["text"]["format"]["schema"]["additionalProperties"] is False
        return httpx.Response(
            200,
            json={
                "output": [{
                    "type": "message",
                    "content": [{
                        "type": "output_text",
                        "text": json.dumps({
                            "score": 3.5,
                            "justification": "The central idea is correct.",
                            "concepts_matched": ["SYN"],
                            "concepts_missed": ["ACK"],
                            "confidence": 0.82,
                        }),
                    }],
                }],
            },
        )

    client = httpx.Client(
        transport=httpx.MockTransport(respond),
        base_url="https://api.openai.com",
    )
    suggestion = OpenAIGrader(api_key="test-key", http_client=client).grade(
        prompt="Explain the handshake.",
        model_answer="SYN, SYN-ACK, ACK.",
        key_concepts=["SYN", "ACK"],
        student_answer="The client sends SYN.",
        max_marks=4.0,
    )

    assert suggestion.score == 3.5
    assert suggestion.confidence == 0.82
    assert suggestion.model_name == "gpt-4o"


def test_grading_sets_a_suggestion_not_a_mark(db_session, marked_sitting):
    session = marked_sitting["session"]
    from app.scoring import score_session

    score_session(db_session, session)
    graded = grade_session_subjective(db_session, session, HeuristicGrader())

    essay_answer = (
        db_session.query(models.Answer)
        .filter(models.Answer.question_id == marked_sitting["essay"].id)
        .first()
    )
    assert graded == 1
    assert essay_answer.ai_score is not None
    assert essay_answer.grading_status == models.GradingStatus.ai_suggested
    # The decisive assertion: no final mark exists yet.
    assert essay_answer.final_score is None


def test_low_confidence_suggestions_are_tagged_for_attention(db_session, marked_sitting):
    session = marked_sitting["session"]
    from app.llm_grading import GradeSuggestion
    from app.scoring import score_session

    class UnsureGrader:
        name = "unsure"

        def grade(self, **kwargs):
            return GradeSuggestion(
                score=4.0, justification="Hard to tell.", confidence=0.2, model_name=self.name
            )

    score_session(db_session, session)
    grade_session_subjective(db_session, session, UnsureGrader())

    essay_answer = (
        db_session.query(models.Answer)
        .filter(models.Answer.question_id == marked_sitting["essay"].id)
        .first()
    )
    assert essay_answer.review_reason == models.ReviewReason.low_confidence


def test_one_grader_failure_does_not_abort_the_sitting(db_session, marked_sitting):
    session = marked_sitting["session"]
    from app.scoring import score_session

    class BrokenGrader:
        name = "broken"

        def grade(self, **kwargs):
            raise RuntimeError("upstream timeout")

    score_session(db_session, session)
    graded = grade_session_subjective(db_session, session, BrokenGrader())

    essay_answer = (
        db_session.query(models.Answer)
        .filter(models.Answer.question_id == marked_sitting["essay"].id)
        .first()
    )
    assert graded == 0
    # Still in the queue, just without a suggestion to speed the examiner up.
    assert essay_answer.grading_status == models.GradingStatus.pending
    assert essay_answer.final_score is None


# ---------------------------------------------------------------------------
# Finalisation
# ---------------------------------------------------------------------------

def test_finalise_marks_objective_and_queues_subjective(db_session, marked_sitting):
    session = marked_sitting["session"]

    report = finalise_session(db_session, session)

    assert session.status == models.SessionStatus.submitted
    assert session.submitted_at is not None
    assert report.total_score == 2.0        # the MCQ, settled immediately
    assert report.pending_review == 1       # the essay, awaiting a person


def test_finalise_is_safe_to_run_twice(db_session, marked_sitting):
    """The scheduler may retry a job; a paper must not be double-scored."""
    session = marked_sitting["session"]

    first = finalise_session(db_session, session)
    second = finalise_session(db_session, session)

    assert first.total_score == second.total_score


def test_auto_submission_is_recorded_as_such(db_session, marked_sitting):
    session = marked_sitting["session"]

    finalise_session(db_session, session, auto=True)

    assert session.auto_submitted is True
    assert session.status == models.SessionStatus.submitted


def test_a_flagged_sitting_is_held_back_from_publication(db_session, marked_sitting):
    session = marked_sitting["session"]
    session.suspicion_score = 75
    db_session.commit()

    report = finalise_session(db_session, session)

    assert report.held_for_proctoring is True


# ---------------------------------------------------------------------------
# Examiner endpoints
# ---------------------------------------------------------------------------

def _paper_answers(client, examiner_headers, session_id):
    response = client.get(
        f"/grading/sessions/{session_id}/answers", headers=examiner_headers
    )
    assert response.status_code == 200, response.text
    return response.json()["answers"]


def _subjective_answer_id(client, examiner_headers, marked_sitting):
    answers = _paper_answers(
        client, examiner_headers, marked_sitting["session"].id
    )
    return next(
        answer["answer_id"]
        for answer in answers
        if answer["question_id"] == marked_sitting["essay"].id
    )


def test_queue_groups_review_work_by_complete_paper(client, db_session, marked_sitting, examiner_headers):
    finalise_session(db_session, marked_sitting["session"])

    res = client.get("/grading/queue", headers=examiner_headers)
    assert res.status_code == 200, res.text
    items = res.json()["items"]

    assert len(items) == 1
    assert items[0]["session_id"] == marked_sitting["session"].id
    assert items[0]["pending_answers"] == 1
    assert items[0]["total_answers"] == 2

    answers = _paper_answers(client, examiner_headers, marked_sitting["session"].id)
    assert {answer["question_id"] for answer in answers} == {
        marked_sitting["mcq"].id,
        marked_sitting["essay"].id,
    }
    essay = next(answer for answer in answers if answer["question_id"] == marked_sitting["essay"].id)
    assert essay["model_answer"]
    assert essay["key_concepts"]


def test_paper_review_includes_proctoring_flags(client, db_session, marked_sitting, examiner_headers):
    session = marked_sitting["session"]
    db_session.add(
        models.ProctorEvent(
            session_id=session.id,
            event_type=models.ProctorEventType.multiple_faces,
            severity=models.Severity.high,
            detail="2 faces detected in frame.",
            suspicion_delta=25,
        )
    )
    session.suspicion_score = 25
    db_session.commit()
    finalise_session(db_session, session)

    response = client.get(
        f"/grading/sessions/{session.id}/answers", headers=examiner_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["proctor_events"][0]["event_type"] == "multiple_faces"
    assert "2 faces" in response.json()["proctor_events"][0]["detail"]


def test_student_dashboard_keeps_attempted_paper_as_submitted(
    client, db_session, marked_sitting, student_headers
):
    finalise_session(db_session, marked_sitting["session"])

    response = client.get("/dashboard/student", headers=student_headers)

    assert response.status_code == 200, response.text
    card = next(
        item for item in response.json() if item["exam_id"] == marked_sitting["exam"].id
    )
    assert card["state"] == "submitted"


def test_a_student_cannot_open_the_grading_queue(client, seed_users, student_headers):
    res = client.get("/grading/queue", headers=student_headers)
    assert res.status_code == 403


def test_examiner_override_sets_the_final_mark(client, db_session, marked_sitting, examiner_headers):
    finalise_session(db_session, marked_sitting["session"])
    answer_id = _subjective_answer_id(client, examiner_headers, marked_sitting)

    res = client.put(
        f"/grading/answers/{answer_id}",
        json={"final_score": 6.5, "examiner_comment": "Missed the sequence-number point."},
        headers=examiner_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["final_score"] == 6.5
    assert body["grading_status"] == "human_reviewed"
    assert body["score_was_overridden"] is True


def test_a_mark_cannot_exceed_what_the_question_is_worth(client, db_session, marked_sitting, examiner_headers):
    finalise_session(db_session, marked_sitting["session"])
    answer_id = _subjective_answer_id(client, examiner_headers, marked_sitting)

    res = client.put(
        f"/grading/answers/{answer_id}", json={"final_score": 99.0}, headers=examiner_headers
    )
    assert res.status_code == 422
    assert "exceeds" in res.json()["detail"]


def test_a_mark_must_use_half_mark_steps(client, db_session, marked_sitting, examiner_headers):
    finalise_session(db_session, marked_sitting["session"])
    answer_id = _subjective_answer_id(client, examiner_headers, marked_sitting)

    res = client.put(
        f"/grading/answers/{answer_id}", json={"final_score": 6.25}, headers=examiner_headers
    )

    assert res.status_code == 422
    assert "0.5" in res.text


def test_publication_is_refused_while_an_answer_is_unmarked(client, db_session, marked_sitting, examiner_headers):
    """
    The single check that makes 'no mark without a human' real rather than a
    convention.
    """
    finalise_session(db_session, marked_sitting["session"])

    res = client.post(
        f"/grading/results/{marked_sitting['session'].id}/publish", headers=examiner_headers
    )
    assert res.status_code == 409
    assert "awaiting examiner review" in res.json()["detail"]


def test_publication_succeeds_once_everything_is_marked(client, db_session, marked_sitting, examiner_headers):
    finalise_session(db_session, marked_sitting["session"])
    answer_id = _subjective_answer_id(client, examiner_headers, marked_sitting)
    client.put(f"/grading/answers/{answer_id}", json={"final_score": 6.0}, headers=examiner_headers)

    res = client.post(
        f"/grading/results/{marked_sitting['session'].id}/publish", headers=examiner_headers
    )
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["is_published"] is True
    assert body["total_score"] == 8.0   # 2 objective + 6 subjective
    assert body["pending_review_count"] == 0


def test_bulk_accept_skips_what_the_model_was_unsure_about(client, db_session, marked_sitting, examiner_headers):
    """
    'Accept all' must not be a way to wave through exactly the answers the
    model said it could not judge.
    """
    from app.scoring import score_session

    score_session(db_session, marked_sitting["session"])

    essay_answer = (
        db_session.query(models.Answer)
        .filter(models.Answer.question_id == marked_sitting["essay"].id)
        .first()
    )
    essay_answer.ai_score = 5.0
    essay_answer.ai_confidence = 0.2
    essay_answer.grading_status = models.GradingStatus.ai_suggested
    db_session.commit()

    res = client.post(
        "/grading/bulk-accept",
        json={"answer_ids": [essay_answer.id], "min_confidence": 0.55},
        headers=examiner_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["accepted"] == 0
    assert essay_answer.id in body["skipped_low_confidence"]
    db_session.refresh(essay_answer)
    assert essay_answer.final_score is None


def test_bulk_accept_never_approves_a_proctor_flagged_paper(
    client, db_session, marked_sitting, examiner_headers
):
    from app.scoring import score_session

    score_session(db_session, marked_sitting["session"])
    essay_answer = (
        db_session.query(models.Answer)
        .filter(models.Answer.question_id == marked_sitting["essay"].id)
        .first()
    )
    essay_answer.ai_score = 5.0
    essay_answer.ai_confidence = 0.95
    essay_answer.grading_status = models.GradingStatus.ai_suggested
    marked_sitting["session"].suspicion_score = marked_sitting["exam"].review_suspicion_threshold
    db_session.commit()

    res = client.post(
        "/grading/bulk-accept",
        json={"answer_ids": [essay_answer.id], "min_confidence": 0.55},
        headers=examiner_headers,
    )
    assert res.status_code == 200, res.text
    assert res.json()["accepted"] == 0
    assert essay_answer.id in res.json()["skipped_manual_review"]
    db_session.refresh(essay_answer)
    assert essay_answer.final_score is None


def test_examiner_can_save_normalised_image_annotations(
    client, db_session, marked_sitting, examiner_headers
):
    finalise_session(db_session, marked_sitting["session"])
    answer_id = _subjective_answer_id(client, examiner_headers, marked_sitting)
    answer = db_session.query(models.Answer).filter(models.Answer.id == answer_id).first()
    answer.image_answer_url = "/uploads/answers/review-test.png"
    db_session.commit()

    strokes = [{
        "color": "#C50F1F",
        "width": 3,
        "points": [{"x": 0.1, "y": 0.2}, {"x": 0.4, "y": 0.5}],
    }]
    notes = [{"x": 0.25, "y": 0.35, "text": "Explain this step.", "color": "#C50F1F"}]
    saved = client.put(
        f"/grading/answers/{answer_id}/annotations",
        json={"strokes": strokes, "notes": notes},
        headers=examiner_headers,
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["strokes"] == strokes
    assert saved.json()["notes"] == notes

    review = client.get(f"/grading/answers/{answer_id}", headers=examiner_headers)
    assert review.status_code == 200, review.text
    assert review.json()["image_annotations"] == strokes
    assert review.json()["image_annotation_notes"] == notes


def test_annotation_points_must_stay_on_the_image(
    client, db_session, marked_sitting, examiner_headers
):
    finalise_session(db_session, marked_sitting["session"])
    answer_id = _subjective_answer_id(client, examiner_headers, marked_sitting)
    answer = db_session.query(models.Answer).filter(models.Answer.id == answer_id).first()
    answer.image_answer_url = "/uploads/answers/review-test.png"
    db_session.commit()

    rejected = client.put(
        f"/grading/answers/{answer_id}/annotations",
        json={"strokes": [{
            "points": [{"x": -0.1, "y": 0.2}, {"x": 0.4, "y": 0.5}],
            "color": "#C50F1F",
            "width": 3,
        }]},
        headers=examiner_headers,
    )
    assert rejected.status_code == 422


def test_marks_cannot_be_changed_on_a_published_result(client, db_session, marked_sitting, examiner_headers):
    finalise_session(db_session, marked_sitting["session"])
    answer_id = _subjective_answer_id(client, examiner_headers, marked_sitting)
    client.put(f"/grading/answers/{answer_id}", json={"final_score": 6.0}, headers=examiner_headers)
    client.post(f"/grading/results/{marked_sitting['session'].id}/publish", headers=examiner_headers)

    res = client.put(
        f"/grading/answers/{answer_id}", json={"final_score": 7.0}, headers=examiner_headers
    )
    assert res.status_code == 409
    assert "Unpublish" in res.json()["detail"]


def test_a_terminated_sitting_appears_in_the_results_list(
    client, db_session, marked_sitting, examiner_headers
):
    """
    A sitting the proctoring engine ended is finished, marked, and the one an
    examiner most needs to look at. Filtering the results list to `submitted`
    alone hid exactly the flagged papers.
    """
    from app.submission import finalise_session

    session = marked_sitting["session"]
    finalise_session(db_session, session, auto=True, terminate=True)
    assert session.status == models.SessionStatus.terminated

    res = client.get("/grading/results", headers=examiner_headers)

    assert res.status_code == 200, res.text
    ids = [r["session_id"] for r in res.json()["items"]]
    assert session.id in ids
