"""
The timed session engine: per-question saves, word limits, image uploads,
consent, and server-side auto-submission.

The theme is that the server is the authority on time and on what a valid
answer is. A client that lies about either — a tampered clock, an over-long
essay, a file that is not an image — should change what the candidate sees and
nothing else.
"""

import io
from datetime import timedelta

import pytest

from app import models
from app.answers import AnswerRejected, count_words, validate_answer
from app.auth import utcnow
from app.schemas import MINIMUM_PUBLISHED_PAPER_SIZE
from app.scheduler import auto_submit_session, deadline_for
from tests.test_attempt import admit, exam_auth, make_question, setup_exam


# ---------------------------------------------------------------------------
# Word counting
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "text,expected",
    [
        ("", 0),
        (None, 0),
        ("one two three", 3),
        ("  spaced   out  ", 2),
        # A hyphenated compound is one word to the person writing it, and the
        # counter under the textarea has to agree with the limit being enforced.
        ("a well-structured answer", 3),
        ("it's fine", 2),
        ("line one\nline two", 4),
    ],
)
def test_word_count(text, expected):
    assert count_words(text) == expected


def test_an_over_long_answer_is_refused_not_truncated(db_session):
    """
    Silently cutting an answer at the limit would mark a candidate down for a
    sentence they believed they had written.
    """
    question = models.Question(
        subject="English",
        question_type=models.QuestionType.short_answer,
        difficulty=models.Difficulty.easy,
        prompt="Define recursion.",
        max_marks=2.0,
        word_limit=5,
    )

    with pytest.raises(AnswerRejected) as exc:
        validate_answer(question, selected_option_ids=None, text_answer="one two three four five six")
    assert "limit is 5" in str(exc.value)

    inside = validate_answer(question, selected_option_ids=None, text_answer="one two three four")
    assert inside.word_count == 4


def test_a_single_choice_question_refuses_two_ticks(db_session):
    question = models.Question(
        subject="CS",
        question_type=models.QuestionType.mcq,
        difficulty=models.Difficulty.easy,
        prompt="Pick one.",
        max_marks=1.0,
    )
    question.options = [
        models.Option(id=1, text="a", is_correct=True),
        models.Option(id=2, text="b", is_correct=False),
    ]

    with pytest.raises(AnswerRejected):
        validate_answer(question, selected_option_ids=[1, 2], text_answer=None)


def test_saving_text_does_not_wipe_an_uploaded_image(db_session):
    """
    Partial application. A candidate who uploads a photo and then types a note
    must not lose the photo, and the reverse must hold too.
    """
    from app.answers import apply

    question = models.Question(
        subject="Maths",
        question_type=models.QuestionType.short_answer,
        difficulty=models.Difficulty.easy,
        prompt="Working.",
        max_marks=5.0,
    )
    answer = models.Answer(session_id=1, question_id=1, image_answer_url="/uploads/answers/x.jpg")

    apply(answer, validate_answer(question, selected_option_ids=None, text_answer="see attached"))

    assert answer.image_answer_url == "/uploads/answers/x.jpg"
    assert answer.text_answer == "see attached"


# ---------------------------------------------------------------------------
# Per-question save over HTTP
# ---------------------------------------------------------------------------

def _open_paper(client, admin_headers, student_headers, **exam_kwargs):
    exam, question_ids = setup_exam(client, admin_headers, **exam_kwargs)
    token = admit(client, student_headers, exam["id"])
    paper = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token))
    assert paper.status_code == 200, paper.text
    return exam, question_ids, token, paper.json()


def test_one_answer_saves_on_its_own(client, admin_headers, student_headers):
    exam, question_ids, token, _ = _open_paper(client, admin_headers, student_headers)
    mcq_id = question_ids[0]
    option_id = (
        client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token))
        .json()["questions"][0]["options"][0]["id"]
    )

    res = client.put(
        f"/exams/{exam['id']}/answers/{mcq_id}",
        json={"selected_option_ids": [option_id]},
        headers=exam_auth(token),
    )
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["question_id"] == mcq_id
    # The countdown comes back with every save, so the client never has to
    # trust its own clock to know how long is left.
    assert body["seconds_remaining"] > 0


def test_review_flag_survives_reload_on_an_unanswered_question(
    client, admin_headers, student_headers
):
    exam, question_ids, token, _ = _open_paper(client, admin_headers, student_headers)
    question_id = question_ids[1]

    saved = client.put(
        f"/exams/{exam['id']}/answers/{question_id}",
        json={"is_flagged": True},
        headers=exam_auth(token),
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["is_flagged"] is True

    reloaded = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token))
    assert reloaded.status_code == 200, reloaded.text
    answers = {answer["question_id"]: answer for answer in reloaded.json()["answers"]}
    assert answers[question_id]["is_flagged"] is True
    assert answers[question_id]["text_answer"] is None


def test_review_flag_can_be_removed_without_changing_the_answer(
    client, admin_headers, student_headers
):
    exam, question_ids, token, _ = _open_paper(client, admin_headers, student_headers)
    question_id = question_ids[1]

    client.put(
        f"/exams/{exam['id']}/answers/{question_id}",
        json={"text_answer": "Keep this answer.", "is_flagged": True},
        headers=exam_auth(token),
    )
    cleared = client.put(
        f"/exams/{exam['id']}/answers/{question_id}",
        json={"is_flagged": False},
        headers=exam_auth(token),
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["is_flagged"] is False

    reloaded = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).json()
    answers = {answer["question_id"]: answer for answer in reloaded["answers"]}
    assert answers[question_id]["text_answer"] == "Keep this answer."
    assert answers[question_id]["is_flagged"] is False


def test_the_server_reports_the_word_count_it_enforced(client, admin_headers, student_headers, db_session):
    exam, question_ids, token, _ = _open_paper(client, admin_headers, student_headers)
    short_answer_id = question_ids[1]

    question = db_session.query(models.Question).filter(models.Question.id == short_answer_id).first()
    question.word_limit = 10
    db_session.commit()

    res = client.put(
        f"/exams/{exam['id']}/answers/{short_answer_id}",
        json={"text_answer": "a well-structured three word"},
        headers=exam_auth(token),
    )
    assert res.status_code == 200, res.text
    assert res.json()["word_count"] == 4
    assert res.json()["word_limit"] == 10


def test_an_over_limit_answer_is_rejected_over_http(client, admin_headers, student_headers, db_session):
    exam, question_ids, token, _ = _open_paper(client, admin_headers, student_headers)
    short_answer_id = question_ids[1]

    question = db_session.query(models.Question).filter(models.Question.id == short_answer_id).first()
    question.word_limit = 3
    db_session.commit()

    res = client.put(
        f"/exams/{exam['id']}/answers/{short_answer_id}",
        json={"text_answer": "one two three four five"},
        headers=exam_auth(token),
    )
    assert res.status_code == 422
    assert "limit is 3" in res.json()["detail"]


def test_a_candidate_cannot_answer_a_question_not_on_their_paper(client, admin_headers, student_headers):
    exam, _, token, _ = _open_paper(client, admin_headers, student_headers)
    stray_id = make_question(client, admin_headers, "mcq", 99)

    res = client.put(
        f"/exams/{exam['id']}/answers/{stray_id}",
        json={"text_answer": "hello"},
        headers=exam_auth(token),
    )
    assert res.status_code == 422
    assert "not on this student's paper" in res.json()["detail"]


def test_clearing_an_answer_returns_it_to_not_attempted(client, admin_headers, student_headers):
    """
    On a negatively-marked paper a candidate needs a way back from a tick they
    regret — scoring zero rather than taking the penalty.
    """
    exam, question_ids, token, paper = _open_paper(
        client, admin_headers, student_headers, negative_marking_enabled=True
    )
    mcq_id = question_ids[0]
    option_id = paper["questions"][0]["options"][0]["id"]

    client.put(
        f"/exams/{exam['id']}/answers/{mcq_id}",
        json={"selected_option_ids": [option_id]},
        headers=exam_auth(token),
    )
    res = client.delete(f"/exams/{exam['id']}/answers/{mcq_id}", headers=exam_auth(token))

    assert res.status_code == 200, res.text
    reloaded = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).json()
    saved = {a["question_id"]: a for a in reloaded["answers"]}
    assert not saved[mcq_id]["selected_option_ids"]


def test_a_login_token_cannot_save_an_answer(client, admin_headers, student_headers):
    """The exam token is the admission ticket; being signed in is not enough."""
    exam, question_ids, _, _ = _open_paper(client, admin_headers, student_headers)

    res = client.put(
        f"/exams/{exam['id']}/answers/{question_ids[1]}",
        json={"text_answer": "hello"},
        headers=student_headers,
    )
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# Image upload
# ---------------------------------------------------------------------------

def _png_bytes(size=(1200, 900)):
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", size, (240, 240, 240)).save(buffer, "PNG")
    return buffer.getvalue()


def _open_paper_with_image(client, admin_headers, student_headers, index=7):
    """
    A published paper whose first question takes an image, padded out to the
    platform minimum.

    Built before the candidate is admitted: an exam's questions are frozen once
    anyone has started sitting it, so attaching afterwards is a 409 by design.
    """
    created = client.post(
        "/exams",
        json={"title": "Handwritten paper", "subject": "Computer Science", "duration_minutes": 60},
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    exam = created.json()

    question_id = make_question(client, admin_headers, "image_upload", index)
    filler = [
        make_question(client, admin_headers, "mcq", 100 + index * 100 + n)
        for n in range(MINIMUM_PUBLISHED_PAPER_SIZE - 1)
    ]
    attached = client.put(
        f"/exams/{exam['id']}/questions",
        json={
            "questions": [
                {"question_id": qid, "order_index": i}
                for i, qid in enumerate([question_id] + filler)
            ]
        },
        headers=admin_headers,
    )
    assert attached.status_code == 200, attached.text
    assert client.post(f"/exams/{exam['id']}/publish", headers=admin_headers).status_code == 200

    token = admit(client, student_headers, exam["id"])
    assert client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).status_code == 200
    return exam, question_id, token


def test_an_uploaded_answer_image_gets_a_thumbnail(client, admin_headers, student_headers, db_session):
    exam, image_question_id, token = _open_paper_with_image(client, admin_headers, student_headers, 7)

    res = client.post(
        f"/exams/{exam['id']}/answers/{image_question_id}/image",
        files={"file": ("answer.png", _png_bytes(), "image/png")},
        headers=exam_auth(token),
    )
    assert res.status_code == 201, res.text
    body = res.json()

    assert body["image_answer_url"].startswith("/uploads/answers/")
    assert body["image_thumbnail_url"].startswith("/uploads/thumbs/")
    assert body["width"] == 1200


def test_an_uploaded_answer_image_can_be_removed(client, admin_headers, student_headers):
    from app.images import absolute_path

    exam, image_question_id, token = _open_paper_with_image(client, admin_headers, student_headers, 70)
    uploaded = client.post(
        f"/exams/{exam['id']}/answers/{image_question_id}/image",
        files={"file": ("answer.png", _png_bytes((80, 60)), "image/png")},
        headers=exam_auth(token),
    ).json()
    original_path = absolute_path(uploaded["image_answer_url"])
    thumbnail_path = absolute_path(uploaded["image_thumbnail_url"])
    assert original_path and thumbnail_path

    removed = client.delete(
        f"/exams/{exam['id']}/answers/{image_question_id}/image",
        headers=exam_auth(token),
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["removed"] is True
    assert absolute_path(uploaded["image_answer_url"]) is None
    assert absolute_path(uploaded["image_thumbnail_url"]) is None

    paper = client.get(f"/exams/{exam['id']}/paper", headers=exam_auth(token)).json()
    answer = next(item for item in paper["answers"] if item["question_id"] == image_question_id)
    assert answer["image_answer_url"] is None


def test_replacing_an_image_keeps_the_old_one_until_the_new_upload_succeeds(
    client, admin_headers, student_headers
):
    from app.images import absolute_path

    exam, image_question_id, token = _open_paper_with_image(client, admin_headers, student_headers, 71)
    first = client.post(
        f"/exams/{exam['id']}/answers/{image_question_id}/image",
        files={"file": ("first.png", _png_bytes((70, 50)), "image/png")},
        headers=exam_auth(token),
    ).json()
    first_path = absolute_path(first["image_answer_url"])
    assert first_path

    rejected = client.post(
        f"/exams/{exam['id']}/answers/{image_question_id}/image",
        files={"file": ("broken.png", b"not an image", "image/png")},
        headers=exam_auth(token),
    )
    assert rejected.status_code == 422
    assert absolute_path(first["image_answer_url"]) == first_path

    replacement = client.post(
        f"/exams/{exam['id']}/answers/{image_question_id}/image",
        files={"file": ("second.png", _png_bytes((90, 65)), "image/png")},
        headers=exam_auth(token),
    )
    assert replacement.status_code == 201, replacement.text
    assert replacement.json()["image_answer_url"] != first["image_answer_url"]
    assert absolute_path(first["image_answer_url"]) is None


def test_a_file_that_is_not_an_image_is_refused(client, admin_headers, student_headers):
    exam, image_question_id, token = _open_paper_with_image(client, admin_headers, student_headers, 8)

    res = client.post(
        f"/exams/{exam['id']}/answers/{image_question_id}/image",
        # A convincing filename and content type; the bytes are what decide.
        files={"file": ("answer.png", b"#!/bin/sh\nrm -rf /", "image/png")},
        headers=exam_auth(token),
    )
    assert res.status_code == 422
    assert "not a readable image" in res.json()["detail"]


def test_the_stored_extension_comes_from_the_bytes_not_the_filename(client, admin_headers, student_headers):
    exam, image_question_id, token = _open_paper_with_image(client, admin_headers, student_headers, 9)

    res = client.post(
        f"/exams/{exam['id']}/answers/{image_question_id}/image",
        files={"file": ("payload.php", _png_bytes((40, 40)), "image/png")},
        headers=exam_auth(token),
    )
    assert res.status_code == 201, res.text
    assert res.json()["image_answer_url"].endswith(".png")


def test_an_upload_path_cannot_escape_the_upload_directory():
    from app.images import absolute_path

    assert absolute_path("/uploads/../../../../etc/passwd") is None
    assert absolute_path("/etc/passwd") is None
    assert absolute_path("") is None


# ---------------------------------------------------------------------------
# Consent
# ---------------------------------------------------------------------------

def test_consent_is_recorded_once(client, admin_headers, student_headers, db_session):
    exam, _, token, _ = _open_paper(client, admin_headers, student_headers)

    res = client.post(
        f"/exams/{exam['id']}/proctoring-consent",
        json={"accepted": True},
        headers=exam_auth(token),
    )
    assert res.status_code == 200, res.text

    session = db_session.query(models.ExamSession).filter(
        models.ExamSession.exam_id == exam["id"]
    ).first()
    first_time = session.proctoring_consent_at
    assert first_time is not None

    client.post(
        f"/exams/{exam['id']}/proctoring-consent",
        json={"accepted": True},
        headers=exam_auth(token),
    )
    db_session.refresh(session)
    assert session.proctoring_consent_at == first_time


def test_refusing_consent_is_not_silently_accepted(client, admin_headers, student_headers):
    exam, _, token, _ = _open_paper(client, admin_headers, student_headers)

    res = client.post(
        f"/exams/{exam['id']}/proctoring-consent",
        json={"accepted": False},
        headers=exam_auth(token),
    )
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# Auto-submission
# ---------------------------------------------------------------------------

def test_deadline_is_the_earlier_of_duration_and_window_close(db_session, seed_users):
    started = utcnow()
    exam = models.Exam(
        title="Windowed",
        subject="CS",
        duration_minutes=120,
        scheduled_end=started + timedelta(minutes=30),
    )
    session = models.ExamSession(exam_id=1, student_id=1, started_at=started)

    # The window closes first, so the candidate gets 30 minutes, not 120.
    assert deadline_for(exam, session) == started + timedelta(minutes=30)


def test_auto_submit_finalises_a_sitting_whose_clock_ran_out(client, admin_headers, student_headers, db_session):
    exam, question_ids, token, paper = _open_paper(client, admin_headers, student_headers)
    option_id = paper["questions"][0]["options"][0]["id"]
    client.put(
        f"/exams/{exam['id']}/answers/{question_ids[0]}",
        json={"selected_option_ids": [option_id]},
        headers=exam_auth(token),
    )

    session = db_session.query(models.ExamSession).filter(
        models.ExamSession.exam_id == exam["id"]
    ).first()
    # Wind the clock back rather than waiting out a 60-minute exam.
    session.started_at = utcnow() - timedelta(minutes=90)
    db_session.commit()

    from app.submission import finalise_session

    finalise_session(db_session, session, auto=True)
    db_session.refresh(session)

    assert session.status == models.SessionStatus.submitted
    assert session.auto_submitted is True
    assert session.result is not None


def test_auto_submit_leaves_a_live_sitting_alone(db_session, seed_users, monkeypatch):
    """
    Between arming and firing, the candidate has usually submitted by hand.
    The job re-checks rather than trusting the schedule.
    """
    exam = models.Exam(title="Live", subject="CS", duration_minutes=60, is_published=True)
    db_session.add(exam)
    db_session.commit()
    db_session.refresh(exam)

    session = models.ExamSession(
        exam_id=exam.id,
        student_id=seed_users["student"].id,
        status=models.SessionStatus.submitted,   # already handed in
        started_at=utcnow() - timedelta(minutes=90),
    )
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    monkeypatch.setattr("app.scheduler.SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    auto_submit_session(session.id)
    db_session.refresh(session)

    # Untouched: no Result was built, because it was not in progress.
    assert session.auto_submitted is False


def test_answers_are_refused_once_the_clock_has_run_out(client, admin_headers, student_headers, db_session):
    exam, question_ids, token, _ = _open_paper(client, admin_headers, student_headers)

    session = db_session.query(models.ExamSession).filter(
        models.ExamSession.exam_id == exam["id"]
    ).first()
    session.started_at = utcnow() - timedelta(minutes=90)
    db_session.commit()

    res = client.put(
        f"/exams/{exam['id']}/answers/{question_ids[1]}",
        json={"text_answer": "too late"},
        headers=exam_auth(token),
    )
    assert res.status_code == 409
    assert "Time is up" in res.json()["detail"]


def test_manual_submit_marks_the_paper(client, admin_headers, student_headers, db_session):
    """
    Submitting by hand goes through the same pipeline as the scheduler, so a
    result exists the moment the candidate hands in.
    """
    exam, question_ids, token, paper = _open_paper(client, admin_headers, student_headers)
    option_id = paper["questions"][0]["options"][0]["id"]
    client.put(
        f"/exams/{exam['id']}/answers/{question_ids[0]}",
        json={"selected_option_ids": [option_id]},
        headers=exam_auth(token),
    )

    res = client.post(f"/exams/{exam['id']}/submit", headers=exam_auth(token))
    assert res.status_code == 200, res.text

    session = db_session.query(models.ExamSession).filter(
        models.ExamSession.exam_id == exam["id"]
    ).first()
    db_session.refresh(session)

    assert session.status == models.SessionStatus.submitted
    assert session.auto_submitted is False
    assert session.result is not None
    # setup_exam builds a paper at the platform minimum, one mark per question.
    assert session.result.max_possible_score == float(MINIMUM_PUBLISHED_PAPER_SIZE)
