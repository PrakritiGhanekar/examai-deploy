import os

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from . import models, schemas
from .auth import create_access_token, get_current_user, require_role, verify_password
from .database import get_db
from .routers import exams_router, questions_router, registration_router

# Schema is owned by Alembic, not by create_all(). Before running the app:
#     alembic upgrade head
# create_all() would silently ignore changes to already-existing tables,
# which is exactly the drift Alembic exists to prevent.

app = FastAPI(title="ExamAI API")

# Allow the Next.js dev server to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve uploaded question/answer images at /uploads/<filename>
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------

@app.post("/auth/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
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
app.include_router(registration_router.router)
