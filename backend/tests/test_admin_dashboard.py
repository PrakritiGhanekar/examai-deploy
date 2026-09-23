from datetime import datetime

from app import models


def test_admin_overview_reports_live_platform_counts(db_session, client, seed_users, admin_headers):
    exam = models.Exam(
        title="Networks",
        subject="Computer Science",
        duration_minutes=60,
        total_marks=20,
        is_published=True,
        created_by=seed_users["examiner"].id,
    )
    db_session.add(exam)
    db_session.flush()
    session = models.ExamSession(
        exam_id=exam.id,
        student_id=seed_users["student"].id,
        status=models.SessionStatus.in_progress,
        suspicion_score=55,
        started_at=datetime.utcnow(),
    )
    invite = models.RegistrationCode(
        code="ABCDEFGH2345",
        role_granted=models.Role.student,
        created_by=seed_users["admin"].id,
    )
    db_session.add_all([session, invite])
    db_session.commit()

    response = client.get("/admin/overview", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total_users"] == 3
    assert body["students"] == 1
    assert body["examiners"] == 1
    assert body["published_exams"] == 1
    assert body["live_sessions"] == 1
    assert body["flagged_sessions"] == 1
    assert body["unused_invites"] == 1


def test_admin_user_directory_supports_role_and_search(client, seed_users, admin_headers):
    response = client.get(
        "/admin/users?role=Student&search=student",
        headers=admin_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["email"] == "student@test.io"
    assert body["items"][0]["role"] == "Student"


def test_admin_recent_sessions_include_student_and_exam(db_session, client, seed_users, admin_headers):
    exam = models.Exam(
        title="Algorithms",
        subject="Computer Science",
        duration_minutes=60,
        total_marks=20,
        created_by=seed_users["examiner"].id,
    )
    db_session.add(exam)
    db_session.flush()
    db_session.add(
        models.ExamSession(
            exam_id=exam.id,
            student_id=seed_users["student"].id,
            status=models.SessionStatus.submitted,
            suspicion_score=10,
        )
    )
    db_session.commit()

    response = client.get("/admin/recent-sessions", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()[0]["student_name"] == "Test Student"
    assert response.json()[0]["exam_title"] == "Algorithms"


def test_admin_dashboard_endpoints_reject_non_admins(client, student_headers):
    assert client.get("/admin/overview", headers=student_headers).status_code == 403
    assert client.get("/admin/users", headers=student_headers).status_code == 403
    assert client.get("/admin/recent-sessions", headers=student_headers).status_code == 403


def test_admin_can_suspend_and_restore_an_account(client, seed_users, admin_headers, student_headers):
    student_id = seed_users["student"].id

    suspended = client.patch(
        f"/admin/users/{student_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert suspended.status_code == 200
    assert suspended.json()["is_active"] is False
    assert client.get("/dashboard/student", headers=student_headers).status_code == 401
    assert client.post(
        "/auth/login",
        json={"email": "student@test.io", "password": "student123"},
    ).status_code == 401

    restored = client.patch(
        f"/admin/users/{student_id}/status",
        headers=admin_headers,
        json={"is_active": True},
    )
    assert restored.status_code == 200
    assert restored.json()["is_active"] is True


def test_admin_cannot_suspend_their_own_account(client, seed_users, admin_headers):
    response = client.patch(
        f"/admin/users/{seed_users['admin'].id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert response.status_code == 409
