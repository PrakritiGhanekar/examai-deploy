"""Authenticated streaming for private uploaded exam assets."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import models
from ..auth import get_current_user
from ..database import get_db
from ..object_storage import StorageError, content_type_for_url, read_url, url_for_key

router = APIRouter(prefix="/media", tags=["media"])


def _may_read(db: Session, user: models.User, stored_url: str) -> bool:
    # A matching database row is required even with a valid object key. This
    # prevents the API from becoming a general-purpose private-bucket reader.
    if db.query(models.Question.id).filter(models.Question.image_url == stored_url).first():
        return True

    answer_query = (
        db.query(models.Answer.id)
        .join(models.ExamSession, models.ExamSession.id == models.Answer.session_id)
        .filter(
            (models.Answer.image_answer_url == stored_url)
            | (models.Answer.image_thumbnail_url == stored_url)
        )
    )
    if user.role == models.Role.student:
        answer_query = answer_query.filter(models.ExamSession.student_id == user.id)
    elif user.role not in (models.Role.admin, models.Role.examiner):
        return False
    return answer_query.first() is not None


@router.get("/{path:path}")
def read_media(
    path: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    try:
        stored_url = url_for_key(path)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.") from exc

    if not _may_read(db, current_user, stored_url):
        # A 404 avoids revealing whether another student's script exists.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")

    try:
        body = read_url(stored_url)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.") from exc

    return Response(
        content=body,
        media_type=content_type_for_url(stored_url),
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )
