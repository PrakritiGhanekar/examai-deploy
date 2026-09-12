import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

os.environ["JWT_SECRET_KEY"] = "test-secret-key"

# TestClient runs the app's lifespan, which would start the auto-submit
# scheduler. Its jobs open their own SessionLocal against the real database
# rather than the per-test one get_db is overridden with, so the sweep would
# run against dev data on every test. Auto-submission is tested by calling the
# job directly instead of waiting on wall-clock time.
os.environ["EXAMAI_DISABLE_SCHEDULER"] = "1"

from app.database import Base, get_db
from app.main import app
from app.auth import hash_password
from app.models import Role, User

# Defaults to SQLite because the suite runs ~100s on it and is the fast inner
# loop. Point TEST_DATABASE_URL at PostgreSQL to run the same suite against the
# deployment engine, which is what catches dialect divergence:
#   TEST_DATABASE_URL=postgresql+psycopg://examai:examai_dev_password@localhost:5432/examai_test
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite:///./test_examai.db")
IS_SQLITE = TEST_DATABASE_URL.startswith("sqlite")


@pytest.fixture(scope="session")
def engine():
    if IS_SQLITE:
        eng = create_engine(
            TEST_DATABASE_URL,
            connect_args={"check_same_thread": False},
            isolation_level=None,  # required for SAVEPOINT-based test isolation with pysqlite
        )

        # Both listeners work around pysqlite's implicit-transaction handling.
        # They must not be applied to other drivers.
        @event.listens_for(eng, "connect")
        def do_connect(dbapi_connection, connection_record):
            dbapi_connection.isolation_level = None

        @event.listens_for(eng, "begin")
        def do_begin(conn):
            conn.exec_driver_sql("BEGIN")
    else:
        eng = create_engine(TEST_DATABASE_URL)

    Base.metadata.drop_all(bind=eng)  # clear anything a previous crashed run left
    Base.metadata.create_all(bind=eng)
    yield eng
    Base.metadata.drop_all(bind=eng)
    eng.dispose()
    if IS_SQLITE and os.path.exists("./test_examai.db"):
        os.remove("./test_examai.db")


@pytest.fixture()
def db_session(engine):
    connection = engine.connect()
    transaction = connection.begin()
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=connection)
    session = TestingSessionLocal()
    session.begin_nested()

    @event.listens_for(session, "after_transaction_end")
    def restart_savepoint(sess, trans):
        if trans.nested and not trans._parent.nested:
            sess.begin_nested()

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def seed_users(db_session):
    users = {
        "admin": User(
            email="admin@test.io", name="Test Admin", role=Role.admin,
            hashed_password=hash_password("admin123"),
        ),
        "examiner": User(
            email="examiner@test.io", name="Test Examiner", role=Role.examiner,
            hashed_password=hash_password("examiner123"),
        ),
        "student": User(
            email="student@test.io", name="Test Student", role=Role.student,
            hashed_password=hash_password("student123"),
        ),
    }
    for u in users.values():
        db_session.add(u)
    db_session.commit()
    for u in users.values():
        db_session.refresh(u)
    return users


def auth_headers(client, email, password):
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers(client, seed_users):
    return auth_headers(client, "admin@test.io", "admin123")


@pytest.fixture()
def examiner_headers(client, seed_users):
    return auth_headers(client, "examiner@test.io", "examiner123")


@pytest.fixture()
def student_headers(client, seed_users):
    return auth_headers(client, "student@test.io", "student123")