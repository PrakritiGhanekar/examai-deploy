from datetime import datetime, timedelta, timezone

from jose import jwt

from app.auth import SECRET_KEY, create_exam_token, hash_token
from app.models import ExamSession, SessionStatus
from app.schemas import MINIMUM_PUBLISHED_PAPER_SIZE

OPEN_EXAM = {
    "title": "Open Exam",
    "subject": "Computer Science",
    "duration_minutes": 60,
    "randomize_questions": True,
    # Draws a full-length paper: publishing enforces the platform minimum, and
    # these tests need a published exam to issue tokens against. What the draw
    # contains is irrelevant here — none of them opens a paper.
    "selection_rules": {"difficulty": {"easy": MINIMUM_PUBLISHED_PAPER_SIZE}},
}


def naive_utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def make_published_exam(client, admin_headers, **overrides):
    payload = dict(OPEN_EXAM)
    payload.update(overrides)
    created = client.post("/exams", json=payload, headers=admin_headers)
    assert created.status_code == 201, created.text
    published = client.post(f"/exams/{created.json()['id']}/publish", headers=admin_headers)
    assert published.status_code == 200, published.text
    return published.json()


def issue(client, headers, exam_id, student_id=None):
    body = {} if student_id is None else {"student_id": student_id}
    return client.post(f"/exams/{exam_id}/access-token", json=body, headers=headers)


def exam_auth(token):
    return {"Authorization": f"Bearer {token}"}


def claims(token):
    return jwt.decode(token, SECRET_KEY, algorithms=["HS256"])


# ---------------------------------------------------------------------------
# Issuing
# ---------------------------------------------------------------------------

def test_student_can_admit_themselves(client, admin_headers, student_headers, seed_users):
    exam = make_published_exam(client, admin_headers)
    res = issue(client, student_headers, exam["id"])
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["exam_id"] == exam["id"]
    assert body["student_id"] == seed_users["student"].id
    assert body["session_id"] > 0


def test_issued_token_is_bound_to_exam_and_student(client, admin_headers, student_headers, seed_users):
    exam = make_published_exam(client, admin_headers)
    token = issue(client, student_headers, exam["id"]).json()["access_token"]

    payload = claims(token)
    assert payload["typ"] == "exam"
    assert payload["exam_id"] == exam["id"]
    assert payload["sub"] == str(seed_users["student"].id)
    assert "jti" in payload


def test_student_cannot_admit_another_student(client, admin_headers, student_headers, seed_users):
    exam = make_published_exam(client, admin_headers)
    res = issue(client, student_headers, exam["id"], student_id=seed_users["admin"].id)
    assert res.status_code == 403


def test_examiner_can_admit_a_student(client, admin_headers, examiner_headers, seed_users):
    exam = make_published_exam(client, admin_headers)
    res = issue(client, examiner_headers, exam["id"], student_id=seed_users["student"].id)
    assert res.status_code == 201, res.text
    assert res.json()["student_id"] == seed_users["student"].id


def test_examiner_must_name_a_student(client, admin_headers, examiner_headers):
    exam = make_published_exam(client, admin_headers)
    res = issue(client, examiner_headers, exam["id"])
    assert res.status_code == 422


def test_cannot_admit_a_non_student(client, admin_headers, seed_users):
    exam = make_published_exam(client, admin_headers)
    res = issue(client, admin_headers, exam["id"], student_id=seed_users["examiner"].id)
    assert res.status_code == 404


def test_cannot_admit_to_unpublished_exam(client, admin_headers, student_headers):
    created = client.post("/exams", json=OPEN_EXAM, headers=admin_headers)
    res = issue(client, student_headers, created.json()["id"])
    assert res.status_code == 409
    assert "not published" in res.json()["detail"]


def test_cannot_admit_before_window_opens(client, admin_headers, student_headers):
    start = naive_utcnow() + timedelta(days=2)
    exam = make_published_exam(
        client, admin_headers,
        scheduled_start=start.isoformat(),
        scheduled_end=(start + timedelta(hours=2)).isoformat(),
    )
    res = issue(client, student_headers, exam["id"])
    assert res.status_code == 409
    assert "not opened" in res.json()["detail"]


def test_cannot_admit_after_window_closes(client, admin_headers, student_headers):
    start = naive_utcnow() - timedelta(days=2)
    exam = make_published_exam(
        client, admin_headers,
        scheduled_start=start.isoformat(),
        scheduled_end=(start + timedelta(hours=2)).isoformat(),
    )
    res = issue(client, student_headers, exam["id"])
    assert res.status_code == 409
    assert "closed" in res.json()["detail"]


def test_can_admit_inside_an_open_window(client, admin_headers, student_headers):
    now = naive_utcnow()
    exam = make_published_exam(
        client, admin_headers,
        scheduled_start=(now - timedelta(hours=1)).isoformat(),
        scheduled_end=(now + timedelta(hours=1)).isoformat(),
        duration_minutes=60,
    )
    assert issue(client, student_headers, exam["id"]).status_code == 201


def test_admission_requires_authentication(client, admin_headers):
    exam = make_published_exam(client, admin_headers)
    res = client.post(f"/exams/{exam['id']}/access-token", json={})
    assert res.status_code == 401


def test_admission_to_unknown_exam_404(client, student_headers, seed_users):
    res = issue(client, student_headers, 999999)
    assert res.status_code == 404


def test_admission_reuses_one_session_row(client, admin_headers, student_headers, db_session, seed_users):
    exam = make_published_exam(client, admin_headers)
    first = issue(client, student_headers, exam["id"]).json()
    second = issue(client, student_headers, exam["id"]).json()

    assert first["session_id"] == second["session_id"]
    assert db_session.query(ExamSession).filter(ExamSession.exam_id == exam["id"]).count() == 1


def test_admission_does_not_start_the_exam(client, admin_headers, student_headers, db_session):
    """started_at and the in_progress transition belong to the Weeks 3-4 engine."""
    exam = make_published_exam(client, admin_headers)
    session_id = issue(client, student_headers, exam["id"]).json()["session_id"]

    session = db_session.query(ExamSession).filter(ExamSession.id == session_id).first()
    assert session.status == SessionStatus.not_started
    assert session.started_at is None


def test_cannot_readmit_a_submitted_session(client, admin_headers, student_headers, db_session, seed_users):
    exam = make_published_exam(client, admin_headers)
    session_id = issue(client, student_headers, exam["id"]).json()["session_id"]

    session = db_session.query(ExamSession).filter(ExamSession.id == session_id).first()
    session.status = SessionStatus.submitted
    db_session.commit()

    res = issue(client, student_headers, exam["id"])
    assert res.status_code == 409
    assert "submitted" in res.json()["detail"]


def test_cannot_readmit_a_terminated_session(client, admin_headers, student_headers, db_session):
    exam = make_published_exam(client, admin_headers)
    session_id = issue(client, student_headers, exam["id"]).json()["session_id"]

    session = db_session.query(ExamSession).filter(ExamSession.id == session_id).first()
    session.status = SessionStatus.terminated
    db_session.commit()

    assert issue(client, student_headers, exam["id"]).status_code == 409


# ---------------------------------------------------------------------------
# Storage: only a hash of the token is persisted
# ---------------------------------------------------------------------------

def test_only_a_hash_of_the_token_is_stored(client, admin_headers, student_headers, db_session):
    exam = make_published_exam(client, admin_headers)
    body = issue(client, student_headers, exam["id"]).json()
    token = body["access_token"]

    session = db_session.query(ExamSession).filter(ExamSession.id == body["session_id"]).first()
    assert session.session_token_hash == hash_token(token)
    assert session.session_token_hash != token
    assert token not in (session.session_token_hash or "")


# ---------------------------------------------------------------------------
# Binding is enforced
# ---------------------------------------------------------------------------

def test_valid_token_reads_own_session(client, admin_headers, student_headers, seed_users):
    exam = make_published_exam(client, admin_headers)
    token = issue(client, student_headers, exam["id"]).json()["access_token"]

    res = client.get(f"/exams/{exam['id']}/session", headers=exam_auth(token))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["exam_id"] == exam["id"]
    assert body["student_id"] == seed_users["student"].id


def test_session_response_hides_suspicion_score(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    token = issue(client, student_headers, exam["id"]).json()["access_token"]

    body = client.get(f"/exams/{exam['id']}/session", headers=exam_auth(token)).json()
    assert "suspicion_score" not in body
    assert "session_token_hash" not in body


def test_token_for_one_exam_is_rejected_on_another(client, admin_headers, student_headers):
    exam_a = make_published_exam(client, admin_headers, title="Exam A")
    exam_b = make_published_exam(client, admin_headers, title="Exam B")
    token = issue(client, student_headers, exam_a["id"]).json()["access_token"]

    res = client.get(f"/exams/{exam_b['id']}/session", headers=exam_auth(token))
    assert res.status_code == 403
    assert "not issued for this exam" in res.json()["detail"]


def test_login_token_cannot_sit_an_exam(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    issue(client, student_headers, exam["id"])
    # student_headers holds a normal login token, not an exam token.
    res = client.get(f"/exams/{exam['id']}/session", headers=student_headers)
    assert res.status_code == 401


def test_exam_token_cannot_call_auth_me(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    token = issue(client, student_headers, exam["id"]).json()["access_token"]
    assert client.get("/auth/me", headers=exam_auth(token)).status_code == 401


def test_exam_token_cannot_read_the_question_bank(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    token = issue(client, student_headers, exam["id"]).json()["access_token"]
    assert client.get("/questions", headers=exam_auth(token)).status_code == 401


def test_exam_token_cannot_issue_another_token(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    token = issue(client, student_headers, exam["id"]).json()["access_token"]
    res = client.post(f"/exams/{exam['id']}/access-token", json={}, headers=exam_auth(token))
    assert res.status_code == 401


def test_tampered_token_rejected(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    token = issue(client, student_headers, exam["id"]).json()["access_token"]
    tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")
    assert client.get(f"/exams/{exam['id']}/session", headers=exam_auth(tampered)).status_code == 401


def test_token_forged_with_wrong_secret_rejected(client, admin_headers, student_headers, seed_users):
    exam = make_published_exam(client, admin_headers)
    issue(client, student_headers, exam["id"])
    forged = jwt.encode(
        {"sub": str(seed_users["student"].id), "exam_id": exam["id"], "typ": "exam",
         "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
        "not-the-real-secret", algorithm="HS256",
    )
    assert client.get(f"/exams/{exam['id']}/session", headers=exam_auth(forged)).status_code == 401


def test_missing_token_rejected(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    issue(client, student_headers, exam["id"])
    assert client.get(f"/exams/{exam['id']}/session").status_code == 401


def test_token_without_a_session_row_rejected(client, admin_headers, student_headers, db_session, seed_users):
    exam = make_published_exam(client, admin_headers)
    body = issue(client, student_headers, exam["id"]).json()

    db_session.query(ExamSession).filter(ExamSession.id == body["session_id"]).delete()
    db_session.commit()

    res = client.get(f"/exams/{exam['id']}/session", headers=exam_auth(body["access_token"]))
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# Rotation and expiry — the anti-sharing behaviour
# ---------------------------------------------------------------------------

def test_reissuing_invalidates_the_previous_token(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    first = issue(client, student_headers, exam["id"]).json()["access_token"]
    second = issue(client, student_headers, exam["id"]).json()["access_token"]

    assert first != second
    assert client.get(f"/exams/{exam['id']}/session", headers=exam_auth(second)).status_code == 200
    stale = client.get(f"/exams/{exam['id']}/session", headers=exam_auth(first))
    assert stale.status_code == 401
    assert "superseded" in stale.json()["detail"]


def test_refresh_rotates_the_token(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    original = issue(client, student_headers, exam["id"]).json()["access_token"]

    res = client.post(f"/exams/{exam['id']}/access-token/refresh", headers=exam_auth(original))
    assert res.status_code == 200, res.text
    refreshed = res.json()["access_token"]

    assert refreshed != original
    assert client.get(f"/exams/{exam['id']}/session", headers=exam_auth(refreshed)).status_code == 200
    assert client.get(f"/exams/{exam['id']}/session", headers=exam_auth(original)).status_code == 401


def test_refresh_requires_an_exam_token(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    issue(client, student_headers, exam["id"])
    res = client.post(f"/exams/{exam['id']}/access-token/refresh", headers=student_headers)
    assert res.status_code == 401


def test_refresh_rejects_a_token_for_another_exam(client, admin_headers, student_headers):
    exam_a = make_published_exam(client, admin_headers, title="A")
    exam_b = make_published_exam(client, admin_headers, title="B")
    token = issue(client, student_headers, exam_a["id"]).json()["access_token"]

    res = client.post(f"/exams/{exam_b['id']}/access-token/refresh", headers=exam_auth(token))
    assert res.status_code == 403


def test_stale_token_cannot_be_refreshed(client, admin_headers, student_headers):
    exam = make_published_exam(client, admin_headers)
    first = issue(client, student_headers, exam["id"]).json()["access_token"]
    issue(client, student_headers, exam["id"])  # rotates, invalidating `first`

    res = client.post(f"/exams/{exam['id']}/access-token/refresh", headers=exam_auth(first))
    assert res.status_code == 401


def test_db_expiry_rejects_token(client, admin_headers, student_headers, db_session):
    """Server-side expiry, independent of the JWT's own exp claim."""
    exam = make_published_exam(client, admin_headers)
    body = issue(client, student_headers, exam["id"]).json()

    session = db_session.query(ExamSession).filter(ExamSession.id == body["session_id"]).first()
    session.session_token_expires_at = naive_utcnow() - timedelta(seconds=1)
    db_session.commit()

    res = client.get(f"/exams/{exam['id']}/session", headers=exam_auth(body["access_token"]))
    assert res.status_code == 401
    assert "expired" in res.json()["detail"]


def test_jwt_expiry_rejects_token(client, admin_headers, student_headers, db_session, seed_users):
    """An expired JWT is refused by signature verification, before any DB check."""
    exam = make_published_exam(client, admin_headers)
    body = issue(client, student_headers, exam["id"]).json()

    expired, expires_at = create_exam_token(
        student_id=seed_users["student"].id, exam_id=exam["id"], expires_minutes=-5
    )
    # Make the stored hash match, so only the JWT exp can be what rejects it.
    session = db_session.query(ExamSession).filter(ExamSession.id == body["session_id"]).first()
    session.session_token_hash = hash_token(expired)
    session.session_token_expires_at = naive_utcnow() + timedelta(minutes=30)
    db_session.commit()

    assert client.get(f"/exams/{exam['id']}/session", headers=exam_auth(expired)).status_code == 401


def test_finished_session_blocks_token_use(client, admin_headers, student_headers, db_session):
    exam = make_published_exam(client, admin_headers)
    body = issue(client, student_headers, exam["id"]).json()

    session = db_session.query(ExamSession).filter(ExamSession.id == body["session_id"]).first()
    session.status = SessionStatus.submitted
    db_session.commit()

    res = client.get(f"/exams/{exam['id']}/session", headers=exam_auth(body["access_token"]))
    assert res.status_code == 409


def test_refresh_after_window_closes_is_refused(client, admin_headers, student_headers, db_session):
    now = naive_utcnow()
    exam = make_published_exam(
        client, admin_headers,
        scheduled_start=(now - timedelta(hours=1)).isoformat(),
        scheduled_end=(now + timedelta(hours=1)).isoformat(),
        duration_minutes=60,
    )
    token = issue(client, student_headers, exam["id"]).json()["access_token"]

    # Close the window behind them.
    from app.models import Exam
    db_session.query(Exam).filter(Exam.id == exam["id"]).update(
        {"scheduled_end": now - timedelta(minutes=1)}
    )
    db_session.commit()

    res = client.post(f"/exams/{exam['id']}/access-token/refresh", headers=exam_auth(token))
    assert res.status_code == 409
    assert "closed" in res.json()["detail"]


def test_two_students_get_independent_sessions(client, admin_headers, student_headers, db_session, seed_users):
    from app.auth import hash_password
    from app.models import Role, User

    second = User(email="student2@test.io", name="Second Student", role=Role.student,
                  hashed_password=hash_password("student123"))
    db_session.add(second)
    db_session.commit()

    exam = make_published_exam(client, admin_headers)
    first_body = issue(client, student_headers, exam["id"]).json()
    second_body = issue(client, admin_headers, exam["id"], student_id=second.id).json()

    assert first_body["session_id"] != second_body["session_id"]
    # Issuing for one student must not invalidate the other's token.
    assert client.get(f"/exams/{exam['id']}/session",
                      headers=exam_auth(first_body["access_token"])).status_code == 200
    assert client.get(f"/exams/{exam['id']}/session",
                      headers=exam_auth(second_body["access_token"])).status_code == 200
