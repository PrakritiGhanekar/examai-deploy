from datetime import datetime, timedelta

from app.schemas import MINIMUM_PUBLISHED_PAPER_SIZE
from tests.test_questions import (
    LONG_ANSWER_PAYLOAD,
    MCQ_PAYLOAD,
    SHORT_ANSWER_PAYLOAD,
)

START = datetime(2026, 10, 1, 9, 0, 0)

EXAM_PAYLOAD = {
    "title": "Data Structures — Mid Term",
    "subject": "Computer Science",
    "duration_minutes": 60,
    "scheduled_start": START.isoformat(),
    "scheduled_end": (START + timedelta(hours=2)).isoformat(),
    "negative_marking_enabled": True,
    "webcam_monitoring_enabled": True,
    "gaze_sensitivity": 0.6,
    "max_tab_switch_warnings": 2,
}


def make_exam(client, headers, **overrides):
    payload = dict(EXAM_PAYLOAD)
    payload.update(overrides)
    res = client.post("/exams", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def attach_full_paper(client, headers, exam_id, count=None):
    """
    Attach enough questions for the exam to be publishable.

    Publishing enforces MINIMUM_PUBLISHED_PAPER_SIZE, so a test that wants a
    published exam has to build a paper an examiner could really publish.
    """
    count = count or MINIMUM_PUBLISHED_PAPER_SIZE
    ids = [make_question(client, headers) for _ in range(count)]
    res = client.put(
        f"/exams/{exam_id}/questions",
        json={"questions": [{"question_id": qid, "order_index": i} for i, qid in enumerate(ids)]},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    return ids


def make_question(client, headers, payload=MCQ_PAYLOAD):
    res = client.post("/questions", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


# ---------------------------------------------------------------------------
# Create + roles
# ---------------------------------------------------------------------------

def test_create_exam(client, admin_headers):
    exam = make_exam(client, admin_headers)
    assert exam["title"] == EXAM_PAYLOAD["title"]
    assert exam["duration_minutes"] == 60
    assert exam["is_published"] is False
    assert exam["total_marks"] == 20


def test_exam_total_must_use_a_supported_scale(client, admin_headers):
    res = client.post(
        "/exams",
        json={**EXAM_PAYLOAD, "total_marks": 30},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_examiner_can_choose_supported_total_marks(client, admin_headers):
    exam = make_exam(client, admin_headers, total_marks=100)
    assert exam["total_marks"] == 100


def test_examiner_can_create_exam(client, examiner_headers):
    exam = make_exam(client, examiner_headers)
    assert exam["id"] > 0


def test_student_cannot_create_exam(client, student_headers):
    res = client.post("/exams", json=EXAM_PAYLOAD, headers=student_headers)
    assert res.status_code == 403


def test_create_exam_requires_auth(client, seed_users):
    res = client.post("/exams", json=EXAM_PAYLOAD)
    assert res.status_code == 401


def test_proctoring_settings_persist(client, admin_headers):
    exam = make_exam(
        client,
        admin_headers,
        webcam_monitoring_enabled=False,
        gaze_sensitivity=0.9,
        max_tab_switch_warnings=0,
    )
    assert exam["webcam_monitoring_enabled"] is False
    assert exam["gaze_sensitivity"] == 0.9
    assert exam["max_tab_switch_warnings"] == 0


def test_proctoring_defaults(client, admin_headers):
    payload = {k: v for k, v in EXAM_PAYLOAD.items()
               if k not in ("webcam_monitoring_enabled", "gaze_sensitivity", "max_tab_switch_warnings")}
    res = client.post("/exams", json=payload, headers=admin_headers)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["webcam_monitoring_enabled"] is True
    assert body["gaze_sensitivity"] == 0.5
    assert body["max_tab_switch_warnings"] == 3


# ---------------------------------------------------------------------------
# Exam configuration constraints
# ---------------------------------------------------------------------------

def test_duration_must_be_positive(client, admin_headers):
    res = client.post("/exams", json={**EXAM_PAYLOAD, "duration_minutes": 0}, headers=admin_headers)
    assert res.status_code == 422


def test_end_must_be_after_start(client, admin_headers):
    res = client.post(
        "/exams",
        json={**EXAM_PAYLOAD, "scheduled_end": (START - timedelta(hours=1)).isoformat()},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_duration_cannot_exceed_window(client, admin_headers):
    res = client.post(
        "/exams",
        json={**EXAM_PAYLOAD, "duration_minutes": 180},  # window is only 120 min
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_duration_may_equal_window(client, admin_headers):
    exam = make_exam(client, admin_headers, duration_minutes=120)
    assert exam["duration_minutes"] == 120


def test_open_ended_window_skips_duration_check(client, admin_headers):
    payload = {k: v for k, v in EXAM_PAYLOAD.items() if k != "scheduled_end"}
    payload["duration_minutes"] = 600
    res = client.post("/exams", json=payload, headers=admin_headers)
    assert res.status_code == 201, res.text


def test_gaze_sensitivity_bounds(client, admin_headers):
    for bad in (-0.1, 1.1):
        res = client.post("/exams", json={**EXAM_PAYLOAD, "gaze_sensitivity": bad}, headers=admin_headers)
        assert res.status_code == 422, f"{bad} should be rejected"


def test_max_tab_switch_warnings_cannot_be_negative(client, admin_headers):
    res = client.post("/exams", json={**EXAM_PAYLOAD, "max_tab_switch_warnings": -1}, headers=admin_headers)
    assert res.status_code == 422


def test_blank_title_rejected(client, admin_headers):
    res = client.post("/exams", json={**EXAM_PAYLOAD, "title": ""}, headers=admin_headers)
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# Selection rules
# ---------------------------------------------------------------------------

def test_selection_rules_by_difficulty(client, admin_headers):
    exam = make_exam(
        client, admin_headers,
        selection_rules={"difficulty": {"easy": 5, "medium": 3, "hard": 2}},
    )
    assert exam["selection_rules"]["difficulty"] == {"easy": 5, "medium": 3, "hard": 2}


def test_selection_rules_by_type_and_difficulty_must_agree(client, admin_headers):
    res = client.post(
        "/exams",
        json={
            **EXAM_PAYLOAD,
            "selection_rules": {
                "difficulty": {"easy": 5},
                "question_type": {"mcq": 8},
            },
        },
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_selection_rules_matching_totals_accepted(client, admin_headers):
    exam = make_exam(
        client, admin_headers,
        selection_rules={
            "difficulty": {"easy": 5, "hard": 3},
            "question_type": {"mcq": 6, "long_answer": 2},
        },
    )
    assert exam["selection_rules"]["question_type"]["mcq"] == 6


def test_selection_rules_reject_zero_counts(client, admin_headers):
    res = client.post(
        "/exams",
        json={**EXAM_PAYLOAD, "selection_rules": {"difficulty": {"easy": 0}}},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_selection_rules_reject_empty(client, admin_headers):
    res = client.post(
        "/exams",
        json={**EXAM_PAYLOAD, "selection_rules": {}},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_selection_rules_reject_unknown_difficulty(client, admin_headers):
    res = client.post(
        "/exams",
        json={**EXAM_PAYLOAD, "selection_rules": {"difficulty": {"trivial": 3}}},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_randomization_requires_selection_rules(client, admin_headers):
    res = client.post(
        "/exams",
        json={**EXAM_PAYLOAD, "randomize_questions": True},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_randomization_with_rules_accepted(client, admin_headers):
    exam = make_exam(
        client, admin_headers,
        randomize_questions=True,
        selection_rules={"difficulty": {"easy": 2}},
    )
    assert exam["randomize_questions"] is True


# ---------------------------------------------------------------------------
# Read / filter / student visibility
# ---------------------------------------------------------------------------

def test_list_exams_paginated(client, admin_headers):
    make_exam(client, admin_headers)
    make_exam(client, admin_headers, title="Second Exam")
    res = client.get("/exams", headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 2
    assert len(body["items"]) == 2


def test_filter_exams_by_subject(client, admin_headers):
    make_exam(client, admin_headers)
    make_exam(client, admin_headers, subject="Physics", title="Physics Final")
    res = client.get("/exams", params={"subject": "Physics"}, headers=admin_headers)
    assert res.json()["total"] == 1
    assert res.json()["items"][0]["subject"] == "Physics"


def test_search_exams_by_title(client, admin_headers):
    make_exam(client, admin_headers, title="Algorithms Quiz")
    make_exam(client, admin_headers, title="Networks Final")
    res = client.get("/exams", params={"search": "algo"}, headers=admin_headers)
    assert res.json()["total"] == 1


def test_get_single_exam(client, admin_headers):
    exam = make_exam(client, admin_headers)
    res = client.get(f"/exams/{exam['id']}", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["id"] == exam["id"]


def test_get_nonexistent_exam_404(client, admin_headers):
    assert client.get("/exams/999999", headers=admin_headers).status_code == 404


def test_student_sees_only_published_exams(client, admin_headers, student_headers):
    draft = make_exam(client, admin_headers, title="Draft Exam")
    published = make_exam(client, admin_headers, title="Published Exam")
    attach_full_paper(client, admin_headers, published["id"])
    assert client.post(f"/exams/{published['id']}/publish", headers=admin_headers).status_code == 200

    body = client.get("/exams", headers=student_headers).json()
    assert body["total"] == 1
    assert body["items"][0]["title"] == "Published Exam"

    # A draft must 404 for a student, not 403 — don't leak that it exists.
    assert client.get(f"/exams/{draft['id']}", headers=student_headers).status_code == 404


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------

def test_update_exam_duration(client, admin_headers):
    exam = make_exam(client, admin_headers)
    res = client.put(f"/exams/{exam['id']}", json={"duration_minutes": 90}, headers=admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["duration_minutes"] == 90


def test_update_rejects_duration_beyond_existing_window(client, admin_headers):
    exam = make_exam(client, admin_headers)  # 2h window
    res = client.put(f"/exams/{exam['id']}", json={"duration_minutes": 200}, headers=admin_headers)
    assert res.status_code == 422


def test_update_can_clear_selection_rules(client, admin_headers):
    exam = make_exam(client, admin_headers, selection_rules={"difficulty": {"easy": 2}})
    res = client.put(f"/exams/{exam['id']}", json={"selection_rules": None}, headers=admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["selection_rules"] is None


def test_update_cannot_orphan_randomization(client, admin_headers):
    exam = make_exam(
        client, admin_headers,
        randomize_questions=True,
        selection_rules={"difficulty": {"easy": 2}},
    )
    res = client.put(f"/exams/{exam['id']}", json={"selection_rules": None}, headers=admin_headers)
    assert res.status_code == 422


def test_student_cannot_update_exam(client, admin_headers, student_headers):
    exam = make_exam(client, admin_headers)
    res = client.put(f"/exams/{exam['id']}", json={"duration_minutes": 30}, headers=student_headers)
    assert res.status_code == 403


def test_update_nonexistent_exam_404(client, admin_headers):
    res = client.put("/exams/999999", json={"duration_minutes": 30}, headers=admin_headers)
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# Question attachment
# ---------------------------------------------------------------------------

def test_attach_questions_to_exam(client, admin_headers):
    exam = make_exam(client, admin_headers)
    q1 = make_question(client, admin_headers, MCQ_PAYLOAD)
    q2 = make_question(client, admin_headers, SHORT_ANSWER_PAYLOAD)

    res = client.put(
        f"/exams/{exam['id']}/questions",
        json={"questions": [
            {"question_id": q2, "order_index": 1},
            {"question_id": q1, "order_index": 0},
        ]},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert [item["question_id"] for item in body] == [q1, q2]  # ordered by order_index
    assert body[0]["question"]["prompt"] == MCQ_PAYLOAD["prompt"]


def test_attachment_replaces_previous_paper(client, admin_headers):
    exam = make_exam(client, admin_headers)
    q1 = make_question(client, admin_headers, MCQ_PAYLOAD)
    q2 = make_question(client, admin_headers, LONG_ANSWER_PAYLOAD)

    client.put(f"/exams/{exam['id']}/questions",
               json={"questions": [{"question_id": q1}]}, headers=admin_headers)
    res = client.put(f"/exams/{exam['id']}/questions",
                     json={"questions": [{"question_id": q2}]}, headers=admin_headers)
    assert [item["question_id"] for item in res.json()] == [q2]


def test_marks_override_stored(client, admin_headers):
    exam = make_exam(client, admin_headers)
    qid = make_question(client, admin_headers)
    res = client.put(
        f"/exams/{exam['id']}/questions",
        json={"questions": [{"question_id": qid, "marks_override": 5}]},
        headers=admin_headers,
    )
    assert res.json()[0]["marks_override"] == 5


def test_marks_override_must_be_positive(client, admin_headers):
    exam = make_exam(client, admin_headers)
    qid = make_question(client, admin_headers)
    res = client.put(
        f"/exams/{exam['id']}/questions",
        json={"questions": [{"question_id": qid, "marks_override": 0}]},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_duplicate_questions_rejected(client, admin_headers):
    exam = make_exam(client, admin_headers)
    qid = make_question(client, admin_headers)
    res = client.put(
        f"/exams/{exam['id']}/questions",
        json={"questions": [{"question_id": qid}, {"question_id": qid}]},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_unknown_question_id_rejected(client, admin_headers):
    exam = make_exam(client, admin_headers)
    res = client.put(
        f"/exams/{exam['id']}/questions",
        json={"questions": [{"question_id": 999999}]},
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_student_cannot_attach_questions(client, admin_headers, student_headers):
    exam = make_exam(client, admin_headers)
    qid = make_question(client, admin_headers)
    res = client.put(
        f"/exams/{exam['id']}/questions",
        json={"questions": [{"question_id": qid}]},
        headers=student_headers,
    )
    assert res.status_code == 403


def test_attached_question_cannot_be_deleted(client, admin_headers):
    exam = make_exam(client, admin_headers)
    qid = make_question(client, admin_headers)
    client.put(f"/exams/{exam['id']}/questions",
               json={"questions": [{"question_id": qid}]}, headers=admin_headers)
    res = client.delete(f"/questions/{qid}", headers=admin_headers)
    assert res.status_code == 409


# ---------------------------------------------------------------------------
# Publish / unpublish
# ---------------------------------------------------------------------------

def test_cannot_publish_empty_exam(client, admin_headers):
    exam = make_exam(client, admin_headers)
    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert res.status_code == 409


def test_publish_exam_with_questions(client, admin_headers):
    exam = make_exam(client, admin_headers)
    attach_full_paper(client, admin_headers, exam["id"])
    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["is_published"] is True


def test_publish_requires_question_marks_to_match_selected_total(client, admin_headers):
    exam = make_exam(client, admin_headers, total_marks=40)
    question_ids = attach_full_paper(client, admin_headers, exam["id"])

    refused = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert refused.status_code == 409
    assert "carries 20 marks" in refused.json()["detail"]
    assert "selected total is 40" in refused.json()["detail"]

    attached = client.put(
        f"/exams/{exam['id']}/questions",
        json={
            "questions": [
                {"question_id": qid, "order_index": index, "marks_override": 2}
                for index, qid in enumerate(question_ids)
            ]
        },
        headers=admin_headers,
    )
    assert attached.status_code == 200, attached.text
    published = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert published.status_code == 200, published.text


def test_publishing_a_paper_below_the_minimum_is_refused(client, admin_headers):
    """
    The platform floor. An exam one question short is refused with a message
    naming the shortfall, so an examiner knows what to do rather than only
    that something was wrong.
    """
    exam = make_exam(client, admin_headers)
    attach_full_paper(client, admin_headers, exam["id"], MINIMUM_PUBLISHED_PAPER_SIZE - 1)

    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)

    assert res.status_code == 409
    detail = res.json()["detail"]
    assert f"{MINIMUM_PUBLISHED_PAPER_SIZE - 1} question(s)" in detail
    assert "Attach 1 more" in detail


def test_a_randomised_exam_is_measured_by_what_its_rules_draw(client, admin_headers):
    """
    Not by the size of the bank it draws from. A 60-question bank drawing five
    would otherwise sail past a minimum the paper does not meet.
    """
    exam = make_exam(
        client, admin_headers,
        randomize_questions=True,
        selection_rules={"difficulty": {"easy": 5}},
    )
    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)

    assert res.status_code == 409
    assert "draw 5 question(s)" in res.json()["detail"]


def test_randomized_exam_publishes_without_attached_questions(client, admin_headers):
    exam = make_exam(
        client, admin_headers,
        randomize_questions=True,
        selection_rules={"difficulty": {"easy": MINIMUM_PUBLISHED_PAPER_SIZE}},
    )
    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert res.status_code == 200, res.text


def test_unpublish_exam(client, admin_headers):
    exam = make_exam(client, admin_headers, randomize_questions=True,
                     selection_rules={"difficulty": {"easy": MINIMUM_PUBLISHED_PAPER_SIZE}})
    client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    res = client.post(f"/exams/{exam['id']}/unpublish", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["is_published"] is False


def test_student_cannot_publish(client, admin_headers, student_headers):
    exam = make_exam(client, admin_headers)
    res = client.post(f"/exams/{exam['id']}/publish", headers=student_headers)
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

def test_delete_exam(client, admin_headers):
    exam = make_exam(client, admin_headers)
    assert client.delete(f"/exams/{exam['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/exams/{exam['id']}", headers=admin_headers).status_code == 404


def test_delete_exam_cascades_attachments(client, admin_headers):
    exam = make_exam(client, admin_headers)
    qid = make_question(client, admin_headers)
    client.put(f"/exams/{exam['id']}/questions",
               json={"questions": [{"question_id": qid}]}, headers=admin_headers)
    assert client.delete(f"/exams/{exam['id']}", headers=admin_headers).status_code == 204
    # The question itself survives, and is now deletable again.
    assert client.delete(f"/questions/{qid}", headers=admin_headers).status_code == 204


def test_student_cannot_delete_exam(client, admin_headers, student_headers):
    exam = make_exam(client, admin_headers)
    res = client.delete(f"/exams/{exam['id']}", headers=student_headers)
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# Configuration freeze once students have started sitting the exam
#
# There is no session-creation endpoint yet (Weeks 3-4), so these insert an
# ExamSession directly to exercise the guard.
# ---------------------------------------------------------------------------

def _start_session(db_session, exam_id, student_id):
    from app.models import ExamSession, SessionStatus

    session = ExamSession(
        exam_id=exam_id,
        student_id=student_id,
        status=SessionStatus.in_progress,
    )
    db_session.add(session)
    db_session.commit()
    return session


def test_cannot_update_exam_once_sat(client, admin_headers, seed_users, db_session):
    exam = make_exam(client, admin_headers)
    _start_session(db_session, exam["id"], seed_users["student"].id)

    res = client.put(f"/exams/{exam['id']}", json={"duration_minutes": 30}, headers=admin_headers)
    assert res.status_code == 409, res.text


def test_cannot_change_questions_once_sat(client, admin_headers, seed_users, db_session):
    exam = make_exam(client, admin_headers)
    qid = make_question(client, admin_headers)
    _start_session(db_session, exam["id"], seed_users["student"].id)

    res = client.put(
        f"/exams/{exam['id']}/questions",
        json={"questions": [{"question_id": qid}]},
        headers=admin_headers,
    )
    assert res.status_code == 409, res.text


def test_cannot_delete_exam_once_sat(client, admin_headers, seed_users, db_session):
    exam = make_exam(client, admin_headers)
    _start_session(db_session, exam["id"], seed_users["student"].id)

    res = client.delete(f"/exams/{exam['id']}", headers=admin_headers)
    assert res.status_code == 409, res.text


def test_cannot_unpublish_exam_once_sat(client, admin_headers, seed_users, db_session):
    exam = make_exam(client, admin_headers, randomize_questions=True,
                     selection_rules={"difficulty": {"easy": 1}})
    client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    _start_session(db_session, exam["id"], seed_users["student"].id)

    res = client.post(f"/exams/{exam['id']}/unpublish", headers=admin_headers)
    assert res.status_code == 409, res.text


def test_scoring_configuration_round_trips(client, admin_headers):
    """
    multi_select_scoring decides whether a partially correct answer earns
    anything, and review_suspicion_threshold decides which papers are held
    back from publication. Both are set by the exam builder, so a create path
    that dropped them would silently mark every paper under the defaults.
    """
    res = client.post(
        "/exams",
        json={
            "title": "Partial credit paper",
            "subject": "Computer Science",
            "duration_minutes": 45,
            "negative_marking_enabled": True,
            "multi_select_scoring": "partial_credit",
            "review_suspicion_threshold": 25,
        },
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["multi_select_scoring"] == "partial_credit"
    assert body["review_suspicion_threshold"] == 25

    updated = client.put(
        f"/exams/{body['id']}",
        json={"multi_select_scoring": "all_or_nothing"},
        headers=admin_headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["multi_select_scoring"] == "all_or_nothing"
