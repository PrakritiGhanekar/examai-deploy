def test_login_success(client, seed_users):
    res = client.post("/auth/login", json={"email": "admin@test.io", "password": "admin123"})
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["role"] == "Admin"
    assert "access_token" in body


def test_login_wrong_password(client, seed_users):
    res = client.post("/auth/login", json={"email": "admin@test.io", "password": "wrong"})
    assert res.status_code == 401


def test_login_unknown_email(client, seed_users):
    res = client.post("/auth/login", json={"email": "nobody@test.io", "password": "whatever"})
    assert res.status_code == 401


def test_me_requires_token(client, seed_users):
    res = client.get("/auth/me")
    assert res.status_code == 401


def test_me_with_valid_token(client, admin_headers):
    res = client.get("/auth/me", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["role"] == "Admin"


def test_admin_only_route_blocks_student(client, student_headers):
    res = client.get("/admin/ping", headers=student_headers)
    assert res.status_code == 403


def test_admin_only_route_allows_admin(client, admin_headers):
    res = client.get("/admin/ping", headers=admin_headers)
    assert res.status_code == 200