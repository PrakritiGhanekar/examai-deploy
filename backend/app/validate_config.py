"""Validate deployment configuration before migrations and startup."""

from __future__ import annotations

import os
from pathlib import Path


def validate() -> None:
    """Exit with an actionable list when deployment settings are unsafe."""
    strict = os.environ.get("EXAMAI_STRICT_CONFIG", "0") == "1"
    errors: list[str] = []

    if strict:
        secret = os.environ.get("JWT_SECRET_KEY", "")
        if len(secret) < 32:
            errors.append("JWT_SECRET_KEY must contain at least 32 characters.")

        database_url = os.environ.get("DATABASE_URL", "")
        if not database_url:
            errors.append("DATABASE_URL is required.")
        elif database_url.startswith("sqlite"):
            errors.append("Strict deployments must use PostgreSQL, not SQLite.")

    grader = os.environ.get("LLM_GRADER", "heuristic").strip().lower()
    if grader == "openai" and not os.environ.get("OPENAI_API_KEY", "").strip():
        errors.append("OPENAI_API_KEY is required when LLM_GRADER=openai.")

    ocr_engine = os.environ.get("OCR_ENGINE", "stub").strip().lower()
    if ocr_engine == "google_vision":
        credentials = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
        if not credentials:
            errors.append(
                "GOOGLE_APPLICATION_CREDENTIALS is required when "
                "OCR_ENGINE=google_vision."
            )
        elif not Path(credentials).is_file():
            errors.append("GOOGLE_APPLICATION_CREDENTIALS does not point to a file.")

    storage_provider = os.environ.get("OBJECT_STORAGE", "local").strip().lower()
    if storage_provider not in ("local", "supabase"):
        errors.append("OBJECT_STORAGE must be either local or supabase.")
    elif storage_provider == "supabase":
        if not os.environ.get("SUPABASE_URL", "").strip():
            errors.append("SUPABASE_URL is required when OBJECT_STORAGE=supabase.")
        if not (
            os.environ.get("SUPABASE_SECRET_KEY", "").strip()
            or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        ):
            errors.append(
                "SUPABASE_SECRET_KEY is required when OBJECT_STORAGE=supabase."
            )
        if not os.environ.get("SUPABASE_STORAGE_BUCKET", "").strip():
            errors.append(
                "SUPABASE_STORAGE_BUCKET is required when OBJECT_STORAGE=supabase."
            )

    upload_dir = os.environ.get("EXAMAI_UPLOAD_DIR", "").strip()
    if upload_dir and storage_provider == "local":
        try:
            Path(upload_dir).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            errors.append(f"EXAMAI_UPLOAD_DIR cannot be created: {exc}")

    if errors:
        formatted = "\n - ".join(errors)
        raise SystemExit(f"Invalid ExamAI configuration:\n - {formatted}")

    print("ExamAI configuration is valid.")


if __name__ == "__main__":
    validate()
