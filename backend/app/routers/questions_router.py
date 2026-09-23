import os
import shutil
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..auth import get_current_user, require_role
from ..database import get_db

router = APIRouter(prefix="/questions", tags=["questions"])

UPLOAD_DIR = os.environ.get(
    "EXAMAI_UPLOAD_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "uploads"),
)
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=schemas.QuestionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def create_question(
    payload: schemas.QuestionCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    question = models.Question(
        subject=payload.subject,
        topic=payload.topic,
        question_type=payload.question_type,
        difficulty=payload.difficulty,
        prompt=payload.prompt,
        max_marks=payload.max_marks,
        negative_marks=payload.negative_marks,
        model_answer=payload.model_answer,
        word_limit=payload.word_limit,
        key_concepts=payload.key_concepts,
        image_url=payload.image_url,
        created_by=current_user.id,
    )
    db.add(question)
    db.flush()  # get question.id before adding options

    if payload.options:
        for opt in payload.options:
            db.add(models.Option(question_id=question.id, text=opt.text, is_correct=opt.is_correct))

    db.commit()
    db.refresh(question)
    return question


# ---------------------------------------------------------------------------
# Upload an image for an image_upload-type question's prompt, or reference art
# ---------------------------------------------------------------------------

@router.post(
    "/upload-image",
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def upload_question_image(file: UploadFile = File(...)):
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image type: {file.content_type}",
        )

    contents = file.file.read()
    if len(contents) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image exceeds 5MB limit.",
        )

    ext = os.path.splitext(file.filename)[1] or ".png"
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(contents)

    return {"image_url": f"/uploads/{filename}"}


# ---------------------------------------------------------------------------
# Get / filter / paginate
# ---------------------------------------------------------------------------

@router.get("", response_model=schemas.PaginatedQuestions)
def get_questions(
    subject: Optional[str] = Query(None, description="Filter by exact subject match"),
    difficulty: Optional[models.Difficulty] = Query(None, description="Filter by difficulty"),
    question_type: Optional[models.QuestionType] = Query(None, description="Filter by question type"),
    topic: Optional[str] = Query(None, description="Filter by topic"),
    search: Optional[str] = Query(None, description="Case-insensitive search within the prompt text"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    query = db.query(models.Question).options(joinedload(models.Question.options))

    if subject:
        query = query.filter(models.Question.subject == subject)
    if difficulty:
        query = query.filter(models.Question.difficulty == difficulty)
    if question_type:
        query = query.filter(models.Question.question_type == question_type)
    if topic:
        query = query.filter(models.Question.topic == topic)
    if search:
        query = query.filter(models.Question.prompt.ilike(f"%{search}%"))

    total = query.distinct().count()
    items = (
        query.order_by(models.Question.id.desc())
        .distinct()
        .offset(offset)
        .limit(limit)
        .all()
    )

    return schemas.PaginatedQuestions(total=total, limit=limit, offset=offset, items=items)


@router.get("/subjects", response_model=List[str])
def get_subjects(db: Session = Depends(get_db)):
    """
    Every distinct subject the bank holds, sorted.

    This exists because the alternative — listing questions and collecting
    their subjects client-side — is wrong as soon as the bank outgrows one
    page. With 240 questions and a page cap of 100, that approach silently
    reported two of the four subjects, so an examiner could not pick the
    other two at all. A DISTINCT over one indexed column answers it in full,
    whatever the bank grows to.

    Declared above /{question_id} on purpose: routes match in declaration
    order, and "subjects" would otherwise be parsed as a question id.
    """
    rows = (
        db.query(models.Question.subject)
        .distinct()
        .order_by(models.Question.subject.asc())
        .all()
    )
    return [subject for (subject,) in rows]


@router.get("/{question_id}", response_model=schemas.QuestionOut)
def get_question(
    question_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    question = (
        db.query(models.Question)
        .options(joinedload(models.Question.options))
        .filter(models.Question.id == question_id)
        .first()
    )
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")
    return question


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------

@router.put(
    "/{question_id}",
    response_model=schemas.QuestionOut,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def update_question(
    question_id: int,
    payload: schemas.QuestionUpdate,
    db: Session = Depends(get_db),
):
    question = db.query(models.Question).filter(models.Question.id == question_id).first()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    update_data = payload.model_dump(exclude_unset=True, exclude={"options"})
    for field, value in update_data.items():
        setattr(question, field, value)

    if payload.options is not None:
        # Replace all options wholesale — simplest correct behavior for edits.
        db.query(models.Option).filter(models.Option.question_id == question.id).delete()
        for opt in payload.options:
            db.add(models.Option(question_id=question.id, text=opt.text, is_correct=opt.is_correct))

    db.commit()
    db.refresh(question)
    return question


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

@router.delete(
    "/{question_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def delete_question(question_id: int, db: Session = Depends(get_db)):
    question = db.query(models.Question).filter(models.Question.id == question_id).first()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    in_use = (
        db.query(models.ExamQuestion)
        .filter(models.ExamQuestion.question_id == question_id)
        .first()
    )
    if in_use:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Question is used in one or more exams and cannot be deleted.",
        )

    db.delete(question)
    db.commit()
    return None
