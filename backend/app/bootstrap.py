"""Create the first production administrator from environment variables.

The command is intentionally idempotent so it can run on every deployment.
It does nothing unless all required BOOTSTRAP_ADMIN_* values are present.
"""

import os

from .auth import hash_password
from .database import SessionLocal
from .models import Role, User


def bootstrap_admin() -> None:
    email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
    name = os.environ.get("BOOTSTRAP_ADMIN_NAME", "ExamAI Admin").strip()

    if not email or not password:
        print("Production admin bootstrap skipped (credentials not configured).")
        return

    if len(password) < 12:
        raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must contain at least 12 characters.")

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            print(f"Production admin already exists: {email}")
            return

        db.add(
            User(
                email=email,
                name=name or "ExamAI Admin",
                role=Role.admin,
                hashed_password=hash_password(password),
                is_active=True,
            )
        )
        db.commit()
        print(f"Created production admin: {email}")
    finally:
        db.close()


if __name__ == "__main__":
    bootstrap_admin()
