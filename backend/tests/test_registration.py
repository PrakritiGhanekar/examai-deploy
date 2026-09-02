from datetime import timedelta

from app.auth import utcnow
from app.models import RegistrationCode, Role, User


def make_code(client, headers, **body):
    res = client.post("/admin/registration-codes", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def register(client, code, email="new@test.io", name="New Student", password="student123"):
    return client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": password, "code": code},
    )


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Issuing codes
# ---------------------------------------------------------------------------

def test_admin_can_generate_a_code(client, admin_headers, seed_users):
    body = make_code(client, admin_headers)
    assert len(body["code"]) == 12
    assert body["role_granted"] == "Student"
    assert body["is_used"] is False
    assert body["is_expired"] is False
    assert body["used_by"] is None
    assert body["created_by"] == seed_users["admin"].id
    assert body["expires_at"] is not None


def test_generated_codes_avoid_ambiguous_characters(client, admin_headers):
    """An admin reads these out loud; 0/O and 1/I/L are what get mis-heard."""
    for _ in range(5):
        code = make_code(client, admin_headers)["code"]
        assert not set(code) & set("01OIL")


def test_codes_are_unique(client, admin_headers):
    codes = {make_code(client, admin_headers)["code"] for _ in range(10)}
    assert len(codes) == 10


def test_expiry_window_is_configurable(client, admin_headers):
    body = make_code(client, admin_headers, expires_in_days=1)
    expires_at = body["expires_at"]
    assert expires_at is not None
    # One day out, give or take the second the request took.
    from datetime import datetime
    delta = datetime.fromisoformat(expires_at) - utcnow()
    assert timedelta(hours=23) < delta <= timedelta(days=1)


def test_admin_can_mint_an_examiner_code(client, admin_headers):
    body = make_code(client, admin_headers, role_granted="Examiner")
    assert body["role_granted"] == "Examiner"


def test_examiner_cannot_generate_codes(client, examiner_headers):
    assert client.post("/admin/registration-codes", json={}, headers=examiner_headers).status_code == 403


def test_student_cannot_generate_codes(client, student_headers):
    assert client.post("/admin/registration-codes", json={}, headers=student_headers).status_code == 403


def test_generating_a_code_requires_auth(client, seed_users):
    assert client.post("/admin/registration-codes", json={}).status_code == 401


# ---------------------------------------------------------------------------
# Listing codes
# ---------------------------------------------------------------------------

def test_list_shows_used_and_unused(client, admin_headers):
    spent = make_code(client, admin_headers)["code"]
    make_code(client, admin_headers)
    assert register(client, spent).status_code == 201

    body = client.get("/admin/registration-codes", headers=admin_headers).json()
    assert body["total"] == 2
    by_code = {item["code"]: item for item in body["items"]}
    assert by_code[spent]["is_used"] is True
    assert by_code[spent]["used_by_name"] == "New Student"
    assert by_code[spent]["used_at"] is not None
    assert sum(1 for item in body["items"] if not item["is_used"]) == 1


def test_list_can_filter_by_used(client, admin_headers):
    spent = make_code(client, admin_headers)["code"]
    make_code(client, admin_headers)
    register(client, spent)

    unused = client.get("/admin/registration-codes?used=false", headers=admin_headers).json()
    assert unused["total"] == 1
    assert unused["items"][0]["is_used"] is False

    used = client.get("/admin/registration-codes?used=true", headers=admin_headers).json()
    assert used["total"] == 1
    assert used["items"][0]["code"] == spent


def test_student_cannot_list_codes(client, student_headers):
    assert client.get("/admin/registration-codes", headers=student_headers).status_code == 403


def test_examiner_cannot_list_codes(client, examiner_headers):
    assert client.get("/admin/registration-codes", headers=examiner_headers).status_code == 403


# ---------------------------------------------------------------------------
# Redeeming a code
# ---------------------------------------------------------------------------

def test_register_creates_a_student_and_returns_a_token(client, admin_headers, db_session):
    code = make_code(client, admin_headers)["code"]
    res = register(client, code)
    assert res.status_code == 201, res.text

    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "new@test.io"
    assert body["user"]["role"] == "Student"

    user = db_session.query(User).filter(User.email == "new@test.io").first()
    assert user is not None
    assert user.role == Role.student


def test_token_from_register_works_immediately(client, admin_headers):
    code = make_code(client, admin_headers)["code"]
    token = register(client, code).json()["access_token"]

    me = client.get("/auth/me", headers=bearer(token))
    assert me.status_code == 200
    assert me.json()["email"] == "new@test.io"


def test_registered_user_can_log_in(client, admin_headers):
    code = make_code(client, admin_headers)["code"]
    register(client, code)

    res = client.post("/auth/login", json={"email": "new@test.io", "password": "student123"})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["role"] == "Student"


def test_registering_marks_the_code_used(client, admin_headers, db_session):
    code = make_code(client, admin_headers)["code"]
    user_id = register(client, code).json()["user"]["id"]

    row = db_session.query(RegistrationCode).filter(RegistrationCode.code == code).first()
    assert row.used_by == user_id
    assert row.used_at is not None


def test_an_examiner_code_creates_an_examiner(client, admin_headers):
    code = make_code(client, admin_headers, role_granted="Examiner")["code"]
    body = register(client, code, email="newexaminer@test.io").json()
    assert body["user"]["role"] == "Examiner"


def test_code_is_matched_case_insensitively_and_trimmed(client, admin_headers):
    code = make_code(client, admin_headers)["code"]
    res = register(client, f"  {code.lower()}  ")
    assert res.status_code == 201, res.text


def test_registration_needs_no_authentication(client, admin_headers):
    """The whole point: the person registering has no account yet."""
    code = make_code(client, admin_headers)["code"]
    res = client.post(
        "/auth/register",
        json={"name": "N", "email": "anon@test.io", "password": "student123", "code": code},
    )
    assert res.status_code == 201, res.text


# ---------------------------------------------------------------------------
# A code works exactly once
# ---------------------------------------------------------------------------

def test_a_code_cannot_be_reused(client, admin_headers, db_session):
    code = make_code(client, admin_headers)["code"]
    assert register(client, code, email="first@test.io").status_code == 201

    second = register(client, code, email="second@test.io")
    assert second.status_code == 409
    assert "already been used" in second.json()["detail"]

    # The second student must not exist, not even partially.
    assert db_session.query(User).filter(User.email == "second@test.io").first() is None


def test_two_students_register_with_different_codes(client, admin_headers, db_session):
    """The acceptance criterion: separate codes, separate accounts, both usable."""
    first_code = make_code(client, admin_headers)["code"]
    second_code = make_code(client, admin_headers)["code"]

    first = register(client, first_code, email="s1@test.io", name="Student One")
    second = register(client, second_code, email="s2@test.io", name="Student Two")
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    first_id = first.json()["user"]["id"]
    second_id = second.json()["user"]["id"]
    assert first_id != second_id

    # Both tokens are live at the same time and identify different people.
    assert client.get("/auth/me", headers=bearer(first.json()["access_token"])).json()["id"] == first_id
    assert client.get("/auth/me", headers=bearer(second.json()["access_token"])).json()["id"] == second_id

    # And both can log in independently afterwards.
    for email in ("s1@test.io", "s2@test.io"):
        res = client.post("/auth/login", json={"email": email, "password": "student123"})
        assert res.status_code == 200, res.text


def test_claiming_a_code_already_taken_mid_request_is_refused(client, admin_headers, db_session):
    """
    The check-then-write window. The conditional UPDATE re-tests used_by at
    write time, so a code claimed after the initial lookup still loses.
    """
    code = make_code(client, admin_headers)["code"]
    row = db_session.query(RegistrationCode).filter(RegistrationCode.code == code).first()
    row.used_by = db_session.query(User).filter(User.role == Role.student).first().id
    row.used_at = utcnow()
    db_session.commit()

    res = register(client, code)
    assert res.status_code == 409


# ---------------------------------------------------------------------------
# Rejections
# ---------------------------------------------------------------------------

def test_unknown_code_rejected(client, seed_users):
    res = register(client, "ZZZZZZZZZZZZ")
    assert res.status_code == 400
    assert "not valid" in res.json()["detail"]


def test_expired_code_rejected(client, admin_headers, db_session):
    code = make_code(client, admin_headers)["code"]
    row = db_session.query(RegistrationCode).filter(RegistrationCode.code == code).first()
    row.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()

    res = register(client, code)
    assert res.status_code == 410
    assert "expired" in res.json()["detail"]


def test_duplicate_email_rejected(client, admin_headers, db_session):
    code = make_code(client, admin_headers)["code"]
    res = register(client, code, email="student@test.io")
    assert res.status_code == 409
    assert "already exists" in res.json()["detail"]

    # And the code is left unspent, so it is not wasted on a failed attempt.
    row = db_session.query(RegistrationCode).filter(RegistrationCode.code == code).first()
    assert row.used_by is None


def test_short_password_rejected(client, admin_headers):
    code = make_code(client, admin_headers)["code"]
    res = client.post(
        "/auth/register",
        json={"name": "N", "email": "short@test.io", "password": "abc", "code": code},
    )
    assert res.status_code == 422


def test_malformed_email_rejected(client, admin_headers):
    code = make_code(client, admin_headers)["code"]
    res = client.post(
        "/auth/register",
        json={"name": "N", "email": "not-an-email", "password": "student123", "code": code},
    )
    assert res.status_code == 422


def test_blank_name_rejected(client, admin_headers):
    code = make_code(client, admin_headers)["code"]
    res = client.post(
        "/auth/register",
        json={"name": "", "email": "blank@test.io", "password": "student123", "code": code},
    )
    assert res.status_code == 422
