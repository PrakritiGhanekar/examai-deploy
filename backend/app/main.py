import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from . import models, schemas
from .auth import create_access_token, get_current_user, require_role, verify_password
from .database import get_db
from .routers import (
    admin_router,
    attempt_router,
    dashboard_router,
    exams_router,
    grading_router,
    media_router,
    proctor_router,
    questions_router,
    registration_router,
)
from .scheduler import shutdown_scheduler, start_scheduler

# Schema is owned by Alembic, not by create_all(). Before running the app:
#     alembic upgrade head
# create_all() would silently ignore changes to already-existing tables,
# which is exactly the drift Alembic exists to prevent.

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    The auto-submit scheduler runs for the life of the process.

    Started here rather than at import time so that importing the app — which
    the tests and Alembic both do — does not spin up background threads. The
    startup sweep inside start_scheduler is what finalises any sitting whose
    deadline passed while the process was down.
    """
    start_scheduler()
    try:
        yield
    finally:
        shutdown_scheduler()


app = FastAPI(title="ExamAI API", lifespan=lifespan)

# Allow local Next.js plus explicitly configured hosted frontends.
configured_origins = [
    origin.strip().rstrip("/")
    for origin in os.environ.get("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
cors_origins = list(
    dict.fromkeys(
        [
            "http://localhost:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
            *configured_origins,
        ]
    )
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health", tags=["system"])
def health_check():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------

@app.post("/auth/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user or not user.is_active or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(data={"sub": str(user.id), "role": user.role.value})
    return schemas.TokenResponse(access_token=token, user=user)


@app.get("/auth/me", response_model=schemas.UserOut)
def read_current_user(current_user: models.User = Depends(get_current_user)):
    return current_user


# Example of a route locked to Admins only, using the same JWT.
@app.get("/admin/ping", dependencies=[Depends(require_role("Admin"))])
def admin_ping():
    return {"message": "You are authenticated as an Admin."}


# ---------------------------------------------------------------------------
# Feature routers
# ---------------------------------------------------------------------------

app.include_router(questions_router.router)
app.include_router(exams_router.router)
app.include_router(attempt_router.router)
app.include_router(proctor_router.router)
app.include_router(grading_router.router)
app.include_router(media_router.router)
app.include_router(dashboard_router.router)
app.include_router(registration_router.router)
app.include_router(admin_router.router)
