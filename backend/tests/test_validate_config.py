import pytest

from app.validate_config import validate


def test_non_strict_local_configuration_needs_no_environment(monkeypatch):
    for name in (
        "EXAMAI_STRICT_CONFIG",
        "JWT_SECRET_KEY",
        "DATABASE_URL",
        "LLM_GRADER",
        "OPENAI_API_KEY",
        "OCR_ENGINE",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "EXAMAI_UPLOAD_DIR",
        "OBJECT_STORAGE",
        "SUPABASE_URL",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_STORAGE_BUCKET",
    ):
        monkeypatch.delenv(name, raising=False)

    validate()


def test_strict_configuration_rejects_unsafe_defaults(monkeypatch):
    monkeypatch.setenv("EXAMAI_STRICT_CONFIG", "1")
    monkeypatch.setenv("JWT_SECRET_KEY", "short")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///examai.db")

    with pytest.raises(SystemExit) as exc_info:
        validate()

    message = str(exc_info.value)
    assert "at least 32 characters" in message
    assert "must use PostgreSQL" in message


def test_openai_grading_requires_a_key(monkeypatch):
    monkeypatch.setenv("LLM_GRADER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        validate()


def test_upload_directory_is_created(monkeypatch, tmp_path):
    upload_dir = tmp_path / "persistent" / "uploads"
    monkeypatch.setenv("EXAMAI_UPLOAD_DIR", str(upload_dir))

    validate()

    assert upload_dir.is_dir()


def test_supabase_storage_requires_all_server_credentials(monkeypatch):
    monkeypatch.setenv("OBJECT_STORAGE", "supabase")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_STORAGE_BUCKET", raising=False)

    with pytest.raises(SystemExit) as exc_info:
        validate()

    message = str(exc_info.value)
    assert "SUPABASE_URL" in message
    assert "SUPABASE_SECRET_KEY" in message
    assert "SUPABASE_STORAGE_BUCKET" in message
