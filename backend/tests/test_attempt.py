"""
The student attempt flow: open a paper, save answers, hand it in.

Scope note - automatic marking, AI grading, proctoring and results are the
Weeks 3-4 and 5-6 engines and are not exercised here because they do not
exist yet. What is tested is that a candidate can sit the exam, that the
answer key never reaches them, and that the clock is the server's.
"""

from datetime import timedelta

from app.auth import utcnow
from app.models import Answer, Exam, ExamSession, SessionStatus
from app.schemas import MINIMUM_PUBLISHED_PAPER_SIZE

SUBJECT = "Computer Science"


def make_question(client, headers, question_type="mcq", index=0):
    payload = {
        "subject": SUBJECT,
        "topic": "Seeded",
        "question_type": question_type,
        "difficulty": "easy",
        "prompt": f"{question_type} prompt {index}",
        "max_marks": 1,
    }
    if question_type in ("mcq", "multi_select"):
        payload["options"] = [
            {"text": "alpha", "is_correct": True},
            {"text": "beta", "is_correct": False},
            {"text": "gamma", "is_correct": False},
        ]
    else:
        payload["model_answer"] = "The reference answer the marker grades against."
    res = client.post("/questions", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def setup_exam(client, admin_headers, duration_minutes=60, **overrides):
    """
    A published paper whose first three questions are one of each answerable
    type, padded out to the platform minimum.

    Only the first three are returned: the tests that use this are about
    sitting and marking a paper, not about its length, so they address the
    three they care about and ignore the filler. The padding exists because
    publishing enforces MINIMUM_PUBLISHED_PAPER_SIZE, and a fixture that
    quietly dodged that rule would be testing a paper no examiner could
    actually publish.
    """
    payload = {
        "title": "Attempt Exam",
        "subject": SUBJECT,
        "duration_minutes": duration_minutes,
    }
    payload.update(overrides)
    created = client.post("/exams", json=payload, headers=admin_headers)
    assert created.status_code == 201, created.text
    exam = created.json()

    question_ids = [
        make_question(client, admin_headers, "mcq", 0),
        make_question(client, admin_headers, "short_answer", 1),
        make_question(client, admin_headers, "long_answer", 2),
    ]
    filler = [
        make_question(client, admin_headers, "mcq", index)
        for index in range(3, MINIMUM_PUBLISHED_PAPER_SIZE)
    ]

    attached = client.put(
        f"/exams/{exam['id']}/questions",
        json={"questions": [{"question_id": qid, "order_index": i}
                            for i, qid in enumerate(question_ids + filler)]},
        headers=admin_headers,
    )
    assert attached.status_code == 200, attached.text

    published = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert published.status_code == 200, published.text
    return published.json(), question_ids


def exam_auth(token):
    return {"Authorization": f"Bearer {token}"}


def admit(client, student_headers, exam_id):
    res = client.post(f"/exams/{exam_id}/access-token", json={}, headers=student_headers)
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


def open_paper(client, admin_headers, student_headers, **exam_kwargs):
    exam, question_ids = setup_exam(client, admin_headers, **exam_kwargs)
    token = admit(client, student_headers, exam["id"])
    paper = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token))
    assert paper.status_code == 200, paper.text
    return exam, question_ids, token, paper.json()


# ---------------------------------------------------------------------------
# Fetching the paper
# ---------------------------------------------------------------------------

def test_student_can_fetch_their_paper(client, admin_headers, student_headers, seed_users):
    exam, question_ids, _, paper = open_paper(client, admin_headers, student_headers)
    assert paper["exam_id"] == exam["id"]
    assert paper["title"] == "Attempt Exam"
    assert paper["duration_minutes"] == 60

    # The paper is the full attached list, in the order it was attached.
    # setup_exam returns only the three questions the attempt tests address by
    # id; the rest is padding to reach the publishable minimum.
    served = [q["id"] for q in paper["questions"]]
    assert len(served) == MINIMUM_PUBLISHED_PAPER_SIZE
    assert served[: len(question_ids)] == question_ids


def test_paper_never_reveals_which_option_is_correct(client, admin_headers, student_headers):
    _, _, _, paper = open_paper(client, admin_headers, student_headers)
    mcq = next(q for q in paper["questions"] if q["question_type"] == "mcq")
    assert mcq["options"]
    for option in mcq["options"]:
        assert "is_correct" not in option


def test_paper_never_reveals_the_model_answer(client, admin_headers, student_headers):
    _, _, _, paper = open_paper(client, admin_headers, student_headers)
    for question in paper["questions"]:
        assert "model_answer" not in question


def test_the_examiner_preview_still_does_expose_the_key(client, admin_headers, student_headers, seed_users):
    """The contrast the student endpoint exists for."""
    exam, _ = setup_exam(client, admin_headers)
    preview = client.get(
        f"/exams/{exam['id']}/paper/preview",
        params={"student_id": seed_users["student"].id},
        headers=admin_headers,
    )
    assert preview.status_code == 200, preview.text
    mcq = next(q for q in preview.json() if q["question_type"] == "mcq")
    assert any(option["is_correct"] for option in mcq["options"])


def test_a_login_token_cannot_fetch_a_paper(client, admin_headers, student_headers):
    exam, _ = setup_exam(client, admin_headers)
    admit(client, student_headers, exam["id"])
    assert client.get(f"/exams/{exam['id']}/paper", headers=student_headers).status_code == 401


def test_a_token_for_another_exam_cannot_fetch_this_paper(client, admin_headers, student_headers):
    first, _ = setup_exam(client, admin_headers)
    second, _ = setup_exam(client, admin_headers)
    token = admit(client, student_headers, first["id"])
    assert client.get(f"/exams/{second['id']}/paper", headers=exam_auth(token)).status_code == 403


def test_fetching_the_paper_requires_a_token(client, admin_headers):
    exam, _ = setup_exam(client, admin_headers)
    assert client.get(f"/exams/{exam['id']}/paper").status_code == 401


# ---------------------------------------------------------------------------
# The clock
# ---------------------------------------------------------------------------

def test_fetching_the_paper_starts_the_session(client, admin_headers, student_headers, db_session):
    exam, _, _, paper = open_paper(client, admin_headers, student_headers)
    assert paper["status"] == "in_progress"
    assert paper["started_at"] is not None

    session = db_session.query(ExamSession).filter(ExamSession.exam_id == exam["id"]).first()
    assert session.status == SessionStatus.in_progress
    assert session.started_at is not None


def test_time_remaining_is_computed_from_the_duration(client, admin_headers, student_headers):
    _, _, _, paper = open_paper(client, admin_headers, student_headers, duration_minutes=30)
    assert 0 < paper["seconds_remaining"] <= 30 * 60
    assert paper["server_time"] is not None


def test_reloading_the_paper_does_not_restart_the_clock(client, admin_headers, student_headers):
    exam, _, token, first = open_paper(client, admin_headers, student_headers)
    second = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).json()
    assert second["started_at"] == first["started_at"]
    assert second["seconds_remaining"] <= first["seconds_remaining"]


def test_reloading_returns_the_same_questions(client, admin_headers, student_headers):
    exam, _, token, first = open_paper(client, admin_headers, student_headers)
    second = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).json()
    assert [q["id"] for q in second["questions"]] == [q["id"] for q in first["questions"]]


def test_time_remaining_is_clamped_to_the_exam_window(client, admin_headers, student_headers, db_session):
    """A 60-minute paper opened 10 minutes before the window shuts gets 10."""
    now = utcnow()
    exam, _, token, _ = open_paper(
        client, admin_headers, student_headers,
        duration_minutes=60,
        scheduled_start=(now - timedelta(hours=1)).isoformat(),
        scheduled_end=(now + timedelta(hours=2)).isoformat(),
    )
    db_session.query(Exam).filter(Exam.id == exam["id"]).update(
        {"scheduled_end": now + timedelta(minutes=10)}
    )
    db_session.commit()

    reloaded = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).json()
    assert reloaded["seconds_remaining"] <= 10 * 60


# ---------------------------------------------------------------------------
# Saving answers
# ---------------------------------------------------------------------------

def test_answers_are_saved(client, admin_headers, student_headers, db_session):
    exam, question_ids, token, paper = open_paper(client, admin_headers, student_headers)
    mcq = next(q for q in paper["questions"] if q["question_type"] == "mcq")

    res = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [
            {"question_id": mcq["id"], "selected_option_ids": [mcq["options"][0]["id"]]},
            {"question_id": question_ids[1], "text_answer": "A brief answer."},
        ]},
        headers=exam_auth(token),
    )
    assert res.status_code == 200, res.text
    assert res.json()["saved"] == 2

    saved = db_session.query(Answer).filter(Answer.question_id == question_ids[1]).first()
    assert saved.text_answer == "A brief answer."


def test_saving_again_updates_rather_than_duplicating(client, admin_headers, student_headers, db_session):
    exam, question_ids, token, _ = open_paper(client, admin_headers, student_headers)
    target = question_ids[1]

    for text in ("first draft", "second draft"):
        res = client.post(
            f"/exams/{exam['id']}/answers",
            json={"answers": [{"question_id": target, "text_answer": text}]},
            headers=exam_auth(token),
        )
        assert res.status_code == 200, res.text

    rows = db_session.query(Answer).filter(Answer.question_id == target).all()
    assert len(rows) == 1
    assert rows[0].text_answer == "second draft"


def test_saved_answers_come_back_with_the_paper(client, admin_headers, student_headers):
    exam, question_ids, token, _ = open_paper(client, admin_headers, student_headers)
    client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": question_ids[2], "text_answer": "An essay."}]},
        headers=exam_auth(token),
    )

    reloaded = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).json()
    assert reloaded["answers"] == [
        {"question_id": question_ids[2], "selected_option_ids": None,
         "text_answer": "An essay.", "image_answer_url": None,
         "image_thumbnail_url": None, "is_flagged": False}
    ]


def test_answering_a_question_not_on_the_paper_is_refused(client, admin_headers, student_headers):
    exam, _, token, _ = open_paper(client, admin_headers, student_headers)
    stray = make_question(client, admin_headers, "short_answer", 99)

    res = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": stray, "text_answer": "nope"}]},
        headers=exam_auth(token),
    )
    assert res.status_code == 422
    assert "not on this student's paper" in res.json()["detail"]


def test_an_option_from_a_different_question_is_refused(client, admin_headers, student_headers):
    exam, question_ids, token, paper = open_paper(client, admin_headers, student_headers)
    mcq = next(q for q in paper["questions"] if q["question_type"] == "mcq")

    res = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": mcq["id"], "selected_option_ids": [999999]}]},
        headers=exam_auth(token),
    )
    assert res.status_code == 422
    assert "do not belong to question" in res.json()["detail"]


def test_selecting_two_options_on_a_single_choice_question_is_refused(client, admin_headers, student_headers):
    exam, _, token, paper = open_paper(client, admin_headers, student_headers)
    mcq = next(q for q in paper["questions"] if q["question_type"] == "mcq")

    res = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": mcq["id"],
                           "selected_option_ids": [o["id"] for o in mcq["options"][:2]]}]},
        headers=exam_auth(token),
    )
    assert res.status_code == 422
    assert "single-choice" in res.json()["detail"]


def test_the_same_question_twice_in_one_save_is_refused(client, admin_headers, student_headers):
    exam, question_ids, token, _ = open_paper(client, admin_headers, student_headers)
    res = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [
            {"question_id": question_ids[1], "text_answer": "one"},
            {"question_id": question_ids[1], "text_answer": "two"},
        ]},
        headers=exam_auth(token),
    )
    assert res.status_code == 422


def test_answers_cannot_be_saved_before_the_paper_is_opened(client, admin_headers, student_headers):
    exam, question_ids = setup_exam(client, admin_headers)
    token = admit(client, student_headers, exam["id"])  # admitted, but never opened the paper

    res = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": question_ids[1], "text_answer": "early"}]},
        headers=exam_auth(token),
    )
    assert res.status_code == 409
    assert "not been started" in res.json()["detail"]


def test_answers_are_refused_once_the_clock_runs_out(client, admin_headers, student_headers, db_session):
    """
    The server's own arithmetic, not the client's. A tampered clock changes
    what the candidate sees and nothing about what is accepted.
    """
    exam, question_ids, token, _ = open_paper(client, admin_headers, student_headers, duration_minutes=30)

    session = db_session.query(ExamSession).filter(ExamSession.exam_id == exam["id"]).first()
    session.started_at = utcnow() - timedelta(minutes=31)
    db_session.commit()

    res = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": question_ids[1], "text_answer": "too late"}]},
        headers=exam_auth(token),
    )
    assert res.status_code == 409
    assert "Time is up" in res.json()["detail"]


def test_a_login_token_cannot_save_answers(client, admin_headers, student_headers):
    exam, question_ids, _, _ = open_paper(client, admin_headers, student_headers)
    res = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": question_ids[1], "text_answer": "x"}]},
        headers=student_headers,
    )
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# Submitting
# ---------------------------------------------------------------------------

def test_submit_marks_the_session_submitted(client, admin_headers, student_headers, db_session):
    exam, _, token, _ = open_paper(client, admin_headers, student_headers)

    res = client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "submitted"
    assert body["submitted_at"] is not None

    session = db_session.query(ExamSession).filter(ExamSession.id == body["id"]).first()
    assert session.status == SessionStatus.submitted


def test_submitting_keeps_the_answers_already_saved(client, admin_headers, student_headers, db_session):
    exam, question_ids, token, _ = open_paper(client, admin_headers, student_headers)
    client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": question_ids[1], "text_answer": "final"}]},
        headers=exam_auth(token),
    )
    client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token))

    saved = db_session.query(Answer).filter(Answer.question_id == question_ids[1]).first()
    assert saved.text_answer == "final"


def test_nothing_can_be_written_after_submitting(client, admin_headers, student_headers):
    exam, question_ids, token, _ = open_paper(client, admin_headers, student_headers)
    assert client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token)).status_code == 200

    late = client.post(
        f"/exams/{exam['id']}/answers",
        json={"answers": [{"question_id": question_ids[1], "text_answer": "after the bell"}]},
        headers=exam_auth(token),
    )
    assert late.status_code == 409
    assert "submitted" in late.json()["detail"]


def test_the_paper_cannot_be_reopened_after_submitting(client, admin_headers, student_headers):
    exam, _, token, _ = open_paper(client, admin_headers, student_headers)
    client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token))
    assert client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).status_code == 409


def test_submitting_twice_is_refused(client, admin_headers, student_headers):
    exam, _, token, _ = open_paper(client, admin_headers, student_headers)
    assert client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token)).status_code == 200
    assert client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token)).status_code == 409


def test_submitting_after_time_is_up_is_still_allowed(client, admin_headers, student_headers, db_session):
    """Answers are already refused by then; refusing the submit too would
    strand the session open."""
    exam, _, token, _ = open_paper(client, admin_headers, student_headers, duration_minutes=30)
    session = db_session.query(ExamSession).filter(ExamSession.exam_id == exam["id"]).first()
    session.started_at = utcnow() - timedelta(minutes=31)
    db_session.commit()

    assert client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token)).status_code == 200


def test_an_unopened_exam_cannot_be_submitted(client, admin_headers, student_headers):
    exam, _ = setup_exam(client, admin_headers)
    token = admit(client, student_headers, exam["id"])
    res = client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token))
    assert res.status_code == 409


def test_a_login_token_cannot_submit(client, admin_headers, student_headers):
    exam, _, _, _ = open_paper(client, admin_headers, student_headers)
    assert client.post(f"/exams/{exam['id']}/submit", headers=student_headers).status_code == 401


# ---------------------------------------------------------------------------
# Two candidates at once
# ---------------------------------------------------------------------------

def test_two_students_sit_the_same_exam_independently(client, admin_headers, student_headers, db_session):
    from app.auth import hash_password
    from app.models import Role, User

    second_student = User(email="student2@test.io", name="Second Student", role=Role.student,
                          hashed_password=hash_password("student123"))
    db_session.add(second_student)
    db_session.commit()

    exam, question_ids = setup_exam(client, admin_headers)

    first_token = admit(client, student_headers, exam["id"])
    second_issue = client.post(
        f"/exams/{exam['id']}/access-token",
        json={"student_id": second_student.id},
        headers=admin_headers,
    )
    second_token = second_issue.json()["access_token"]

    for token in (first_token, second_token):
        assert client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).status_code == 200

    client.post(f"/exams/{exam['id']}/answers",
                json={"answers": [{"question_id": question_ids[1], "text_answer": "from student one"}]},
                headers=exam_auth(first_token))
    client.post(f"/exams/{exam['id']}/answers",
                json={"answers": [{"question_id": question_ids[1], "text_answer": "from student two"}]},
                headers=exam_auth(second_token))

    # One submits; the other is untouched and can carry on.
    assert client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(first_token)).status_code == 200
    assert client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(second_token)).status_code == 200

    texts = {row.text_answer for row in db_session.query(Answer).filter(
        Answer.question_id == question_ids[1]).all()}
    assert texts == {"from student one", "from student two"}
