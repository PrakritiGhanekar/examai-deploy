"""
Registration by admin-issued code.

Issuing a code and redeeming it are two ends of one rule — a code works once —
so both live here rather than being split across an admin router and the auth
routes in main.py. Nothing else in the API depends on either.
"""

import secrets
from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..auth import create_access_token, get_current_user, hash_password, require_role, utcnow
from ..database import get_db

router = APIRouter(tags=["registration"])

# No 0/O/1/I/L: an admin reads these out loud, and those pairs are what get
# mis-heard and mis-typed. 12 characters from a 32-symbol alphabet is 60 bits
# of entropy, far more than a guessing attacker can work through against a
# single-use, expiring code.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 12


def generate_code(db: Session) -> str:
    """
    A fresh code that no row already holds. The unique index on
    registration_codes.code is the real guarantee; this loop only avoids
    failing the insert on a collision that is already vanishingly unlikely.
    """
    for _ in range(10):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if not db.query(models.RegistrationCode).filter(models.RegistrationCode.code == code).first():
            return code
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Could not generate an unused registration code. Try again.",
    )


# ---------------------------------------------------------------------------
# Admin: issue and review codes
# ---------------------------------------------------------------------------

@router.post(
    "/admin/registration-codes",
    response_model=schemas.RegistrationCodeOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("Admin"))],
)
def create_registration_code(
    payload: Optional[schemas.RegistrationCodeCreate] = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Generate one code for one account. The response carries it in plain text."""
    payload = payload or schemas.RegistrationCodeCreate()

    code = models.RegistrationCode(
        code=generate_code(db),
        role_granted=payload.role_granted,
        created_by=current_user.id,
        expires_at=utcnow() + timedelta(days=payload.expires_in_days),
    )
    db.add(code)
    db.commit()
    db.refresh(code)
    return code


@router.get(
    "/admin/registration-codes",
    response_model=schemas.PaginatedRegistrationCodes,
    dependencies=[Depends(require_role("Admin"))],
)
def list_registration_codes(
    used: Optional[bool] = Query(None, description="Filter to only spent (true) or only unspent (false) codes"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(models.RegistrationCode).options(
        joinedload(models.RegistrationCode.used_by_user)
    )
    if used is True:
        query = query.filter(models.RegistrationCode.used_by.isnot(None))
    elif used is False:
        query = query.filter(models.RegistrationCode.used_by.is_(None))

    total = query.count()
    items = (
        query.order_by(models.RegistrationCode.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return schemas.PaginatedRegistrationCodes(
        total=total, limit=limit, offset=offset, items=items
    )


# ---------------------------------------------------------------------------
# Public: redeem a code
# ---------------------------------------------------------------------------

invalid_code_exception = HTTPException(
    status_code=status.HTTP_400_BAD_REQUEST,
    detail="That registration code is not valid.",
)


@router.post(
    "/auth/register",
    response_model=schemas.TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(payload: schemas.RegisterRequest, db: Session = Depends(get_db)):
    """
    Create an account against a code an admin issued. Returns the same shape as
    /auth/login, so the client signs the new user straight in.
    """
    submitted = payload.code.strip().upper()
    code = (
        db.query(models.RegistrationCode)
        .filter(models.RegistrationCode.code == submitted)
        .first()
    )
    # A code that does not exist and a code that was never yours are the same
    # answer: saying which would turn this into a code oracle.
    if code is None:
        raise invalid_code_exception
    if code.is_used:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That registration code has already been used.",
        )
    if code.is_expired:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="That registration code has expired. Ask an admin for a new one.",
        )

    email = payload.email.lower()
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email already exists.",
        )

    user = models.User(
        email=email,
        name=payload.name.strip(),
        role=code.role_granted,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.flush()  # assigns user.id, and surfaces a racing duplicate email
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email already exists.",
        )

    # This, not the check above, is what makes a code single-use. The WHERE
    # clause re-tests used_by at write time: if a concurrent registration
    # claimed the code in between, this UPDATE matches no row and we back the
    # whole thing out. Checking first and writing later would let both through.
    claimed = (
        db.query(models.RegistrationCode)
        .filter(
            models.RegistrationCode.id == code.id,
            models.RegistrationCode.used_by.is_(None),
        )
        .update(
            {"used_by": user.id, "used_at": utcnow()},
            synchronize_session=False,
        )
    )
    if claimed != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That registration code has already been used.",
        )

    db.commit()
    db.refresh(user)

    token = create_access_token(data={"sub": str(user.id), "role": user.role.value})
    return schemas.TokenResponse(access_token=token, user=user)
