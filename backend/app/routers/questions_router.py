import json
import os
from typing import List, Optional

import httpx

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..auth import get_current_user, require_role
from ..database import get_db
from ..images import UploadRejected, store_question_image

router = APIRouter(prefix="/questions", tags=["questions"])

TRANSLATION_LANGUAGES = {"hi": "Hindi", "mr": "Marathi", "kn": "Kannada", "gu": "Gujarati"}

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
        translations={},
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
    contents = file.file.read()
    try:
        image_url = store_question_image(contents)
    except UploadRejected as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return {"image_url": image_url}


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

    # No explicit join is part of this query: joinedload adds a loader join and
    # SQLAlchemy de-duplicates the returned Question entities itself. Applying
    # SQL DISTINCT to every selected column breaks PostgreSQL as soon as a JSON
    # field (key_concepts/translations) is present because json has no equality
    # operator. Counting and paging the base entity avoids that invalid SQL.
    total = query.count()
    items = (
        query.order_by(models.Question.id.desc())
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
    if "prompt" in update_data and update_data["prompt"] != question.prompt:
        question.translations = {}
    for field, value in update_data.items():
        setattr(question, field, value)

    if payload.options is not None:
        # Replace all options wholesale — simplest correct behavior for edits.
        db.query(models.Option).filter(models.Option.question_id == question.id).delete()
        for opt in payload.options:
            db.add(models.Option(question_id=question.id, text=opt.text, is_correct=opt.is_correct))
        question.translations = {}

    db.commit()
    db.refresh(question)
    return question


@router.post(
    "/{question_id}/translations/generate",
    response_model=schemas.QuestionOut,
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def generate_question_translations(
    question_id: int,
    db: Session = Depends(get_db),
):
    """Generate and persist student-facing translations when an examiner asks."""
    question = (
        db.query(models.Question)
        .options(joinedload(models.Question.options))
        .filter(models.Question.id == question_id)
        .first()
    )
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Translation generation is not configured. Set OPENAI_API_KEY on the backend.",
        )

    source = {
        "prompt": question.prompt,
        "options": [{"id": option.id, "text": option.text} for option in question.options],
    }
    languages = {code: name for code, name in TRANSLATION_LANGUAGES.items()}
    schema = {
        "type": "object",
        "properties": {
            lang: {
                "type": "object",
                "properties": {
                    "prompt": {"type": "string"},
                    "options": {
                        "type": "object",
                        "properties": {str(option.id): {"type": "string"} for option in question.options},
                        "required": [str(option.id) for option in question.options],
                        "additionalProperties": False,
                    },
                },
                "required": ["prompt", "options"],
                "additionalProperties": False,
            }
            for lang in languages
        },
        "required": list(languages),
        "additionalProperties": False,
    }
    try:
        response = httpx.post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=45.0,
            json={
                "model": os.environ.get("QUESTION_TRANSLATION_MODEL", "gpt-4o-mini"),
                "store": False,
                "input": [
                    {"role": "system", "content": "Translate exam question text accurately into the requested Indian language. Preserve meaning, numbers, formulas, code, and technical terms. Do not answer or solve the question. Return only the requested translations."},
                    {"role": "user", "content": json.dumps({"source_language": "English", "languages": languages, "question": source}, ensure_ascii=False)},
                ],
                "text": {"format": {"type": "json_schema", "name": "question_translations", "strict": True, "schema": schema}},
            },
        )
        response.raise_for_status()
        payload = response.json()
        output = next(
            content["text"]
            for item in payload.get("output", []) if item.get("type") == "message"
            for content in item.get("content", []) if content.get("type") == "output_text"
        )
        translations = json.loads(output)
    except (httpx.HTTPError, KeyError, StopIteration, ValueError) as exc:
        raise HTTPException(status_code=502, detail="OpenAI could not generate translations. Please try again.") from exc

    question.translations = translations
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
