from app import models
from app.auth import hash_password
from app.object_storage import LocalObjectStorage


def _question(db_session, creator_id, image_url):
    question = models.Question(
        subject="Media",
        topic="Access",
        question_type=models.QuestionType.image_upload,
        difficulty=models.Difficulty.easy,
        prompt="Upload a page",
        max_marks=4,
        image_url=image_url,
        created_by=creator_id,
    )
    db_session.add(question)
    db_session.commit()
    db_session.refresh(question)
    return question


def test_question_art_requires_login(
    client, db_session, seed_users, student_headers, monkeypatch, tmp_path
):
    monkeypatch.setenv("OBJECT_STORAGE", "local")
    monkeypatch.setenv("EXAMAI_UPLOAD_DIR", str(tmp_path))
    LocalObjectStorage().put("questions/prompt.png", b"prompt-image", "image/png")
    _question(db_session, seed_users["admin"].id, "/uploads/questions/prompt.png")

    assert client.get("/media/questions/prompt.png").status_code == 401
    response = client.get("/media/questions/prompt.png", headers=student_headers)
    assert response.status_code == 200
    assert response.content == b"prompt-image"
    assert response.headers["content-type"] == "image/png"


def test_student_cannot_read_another_students_script(
    client,
    db_session,
    seed_users,
    student_headers,
    examiner_headers,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("OBJECT_STORAGE", "local")
    monkeypatch.setenv("EXAMAI_UPLOAD_DIR", str(tmp_path))
    LocalObjectStorage().put("answers/private.png", b"private-script", "image/png")

    question = _question(db_session, seed_users["admin"].id, None)
    exam = models.Exam(
        title="Storage access",
        subject="Media",
        duration_minutes=30,
        total_marks=20,
        created_by=seed_users["examiner"].id,
    )
    db_session.add(exam)
    db_session.flush()
    session = models.ExamSession(
        exam_id=exam.id,
        student_id=seed_users["student"].id,
        status=models.SessionStatus.submitted,
    )
    db_session.add(session)
    db_session.flush()
    db_session.add(
        models.Answer(
            session_id=session.id,
            question_id=question.id,
            image_answer_url="/uploads/answers/private.png",
        )
    )

    other = models.User(
        email="other@test.io",
        name="Other Student",
        role=models.Role.student,
        hashed_password=hash_password("student123"),
    )
    db_session.add(other)
    db_session.commit()
    login = client.post(
        "/auth/login",
        json={"email": "other@test.io", "password": "student123"},
    )
    assert login.status_code == 200, login.text
    login = login.json()
    other_headers = {"Authorization": f"Bearer {login['access_token']}"}

    assert client.get("/media/answers/private.png", headers=other_headers).status_code == 404
    own = client.get("/media/answers/private.png", headers=student_headers)
    assert own.status_code == 200
    assert own.content == b"private-script"
    assert client.get("/media/answers/private.png", headers=examiner_headers).status_code == 200
