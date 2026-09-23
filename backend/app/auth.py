import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from .database import get_db
from .models import ExamSession, SessionStatus, User

# --- Config -----------------------------------------------------------
# NEVER hardcode this in real deployments. Set it as an environment
# variable, e.g.: export JWT_SECRET_KEY="a-long-random-string"
SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-only-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

# Exam access tokens are deliberately short-lived and refreshed during the
# sitting. See issue_exam_token() for what that does and does not guarantee.
EXAM_TOKEN_EXPIRE_MINUTES = int(os.environ.get("EXAM_TOKEN_EXPIRE_MINUTES", "15"))

# Every token carries a "typ" claim. Without it, a login token would be
# accepted wherever an exam token is required and vice versa — the two grant
# very different things, so each is checked explicitly.
TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_EXAM = "exam"


def utcnow() -> datetime:
    """
    Naive UTC, matching the DateTime columns elsewhere in the schema.
    (datetime.utcnow() is deprecated from 3.12, hence the longer form.)
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


# --- Password hashing ---------------------------------------------------
def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


# --- JWT creation ---------------------------------------------------------
def create_access_token(data: dict, expires_minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES) -> str:
    to_encode = data.copy()
    to_encode.setdefault("typ", TOKEN_TYPE_ACCESS)
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_exam_token(
    student_id: int,
    exam_id: int,
    expires_minutes: int = EXAM_TOKEN_EXPIRE_MINUTES,
) -> tuple:
    """
    Mint a token bound to one (student, exam) pair. Returns (token, expires_at).

    The jti makes each issue unique even for the same pair within the same
    second, so re-issuing always produces a different token — which is what
    lets the stored hash invalidate the previous one.
    """
    expires_at = utcnow() + timedelta(minutes=expires_minutes)
    payload = {
        "sub": str(student_id),
        "exam_id": exam_id,
        "typ": TOKEN_TYPE_EXAM,
        "jti": uuid.uuid4().hex,
        "exp": expires_at.replace(tzinfo=timezone.utc),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM), expires_at


# --- JWT verification / current-user dependency --------------------------
credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        # An exam token authorises sitting one exam, not using the wider API.
        if payload.get("typ") != TOKEN_TYPE_ACCESS:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.id == int(user_id)).first()
    if user is None or not user.is_active:
        raise credentials_exception
    return user


def require_role(*allowed_roles: str):
    """Dependency factory: require_role("Admin") restricts a route to Admins only."""

    def role_checker(user: User = Depends(get_current_user)) -> User:
        if user.role.value not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return user

    return role_checker

# --- Exam access tokens -------------------------------------------------
#
# What the short-lived + rotating design does and does not achieve:
#
#   * A token is bound to one (student, exam) pair and is rejected on any
#     other exam, and cannot be used as a login token.
#   * Only the newest issued token works: the stored hash is overwritten on
#     every issue/refresh, so a copy handed to someone else stops working the
#     moment the real student refreshes.
#   * A leaked token dies within EXAM_TOKEN_EXPIRE_MINUTES unless refreshed,
#     and refreshing rotates it — so two parties cannot both keep it alive.
#
# It does NOT make simultaneous use of one token impossible within a single
# token lifetime; bearer tokens cannot. Detecting that needs the device and
# behavioural signals from the Weeks 3-4 proctoring engine.

exam_token_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Exam session token is invalid or has been superseded.",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_exam_session(
    exam_id: int,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> ExamSession:
    """
    Validate an exam access token against the path's exam_id and return the
    bound ExamSession. exam_id is taken from the path by FastAPI, so this
    dependency only works on routes carrying an {exam_id} parameter.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise exam_token_exception

    if payload.get("typ") != TOKEN_TYPE_EXAM:
        # A login token must not be usable to sit an exam.
        raise exam_token_exception

    subject = payload.get("sub")
    token_exam_id = payload.get("exam_id")
    if subject is None or token_exam_id is None:
        raise exam_token_exception

    if int(token_exam_id) != int(exam_id):
        # Correctly signed, but issued for a different exam.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This token was not issued for this exam.",
        )

    session = (
        db.query(ExamSession)
        .filter(
            ExamSession.exam_id == int(exam_id),
            ExamSession.student_id == int(subject),
        )
        .first()
    )
    if session is None:
        raise exam_token_exception

    # Compare against the stored hash: this is what invalidates older tokens.
    if not session.session_token_hash or session.session_token_hash != hash_token(token):
        raise exam_token_exception

    if not session.session_token_expires_at or session.session_token_expires_at <= utcnow():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Exam session token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if session.status in (SessionStatus.submitted, SessionStatus.terminated):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This exam session is already {session.status.value}.",
        )

    return session
