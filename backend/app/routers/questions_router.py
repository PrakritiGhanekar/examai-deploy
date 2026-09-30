import json
import os
import re
from io import BytesIO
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


def _parse_imported_questions(text: str):
    """Turn commonly numbered exam-paper text into editable question drafts."""
    starts = list(re.finditer(r"(?im)^\s*(?:(?:question|q)\s*)?\d{1,3}[.)\]:-]\s*", text))
    if not starts and text.strip():
        starts = [re.match(r"", text)]
    questions = []
    for index, start in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        block = text[start.end():end].strip() if start.end() else text[start.start():end].strip()
        if not block:
            continue
        option_matches = list(re.finditer(r"(?im)^\s*(?:\(([A-D])\)|([A-D])[).:])\s*(.+?)\s*$", block))
        options = []
        if len(option_matches) >= 2:
            prompt = block[:option_matches[0].start()].strip()
            options = [{"text": match.group(3).strip(), "is_correct": False} for match in option_matches]
        else:
            prompt = block
        prompt = re.sub(r"(?im)^\s*(?:answer|correct answer|solution)\s*[:\-].*$", "", prompt).strip()
        prompt = re.sub(r"(?m)\n\s*\n+", "\n", prompt)
        if prompt:
            questions.append({"prompt": prompt, "question_type": "mcq" if options else "short_answer", "max_marks": 1 if options else 2, "options": options})
    return questions


@router.post("/import-document", dependencies=[Depends(require_role("Admin", "Examiner"))])
async def import_question_document(file: UploadFile = File(...)):
    """Extract numbered questions from a text, DOCX, or text-based PDF file."""
    name = (file.filename or "").lower()
    contents = await file.read(12 * 1024 * 1024 + 1)
    if len(contents) > 12 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="The document must be 12 MB or smaller.")
    try:
        if name.endswith(".txt"):
            text = contents.decode("utf-8-sig")
        elif name.endswith(".docx"):
            from docx import Document
            document = Document(BytesIO(contents))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        elif name.endswith(".pdf"):
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(contents)).pages)
        else:
            raise HTTPException(status_code=400, detail="Choose a PDF, DOCX, or TXT question paper.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail="We could not read this document. Try a valid PDF, DOCX, or TXT file.") from exc
    questions = _parse_imported_questions(text)
    if not questions:
        raise HTTPException(status_code=422, detail="No numbered questions were found. Use a text-based file with questions numbered like 1. or Q1.")
    return {"questions": questions, "total": len(questions)}


def _safe_openai_error(exc: httpx.HTTPStatusError) -> str:
    status_code = exc.response.status_code
    try:
        payload = exc.response.json()
        message = payload.get("error", {}).get("message") or payload.get("detail")
    except ValueError:
        message = exc.response.text

    if status_code in {401, 403}:
        return "OpenAI rejected the API key. Check the OPENAI_API_KEY saved on Render."
    if status_code == 429:
        return "OpenAI rate limit or billing quota was reached. Check API billing/credits for this key."
    if status_code == 400 and message:
        return f"OpenAI could not use the translation request: {message}"
    return "OpenAI could not generate translations. Please try again."


def _extract_openai_output_text(payload: dict) -> str:
    if isinstance(payload.get("output_text"), str):
        return payload["output_text"]

    for item in payload.get("output", []):
        if item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"} and isinstance(content.get("text"), str):
                return content["text"]

    choice = (payload.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    if isinstance(message.get("content"), str):
        return message["content"]

    raise ValueError("OpenAI response did not include translated text.")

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
        model = os.environ.get("QUESTION_TRANSLATION_MODEL", "gpt-4o-mini")
        messages = [
            {"role": "system", "content": "Translate exam question text accurately into the requested Indian language. Preserve meaning, numbers, formulas, code, and technical terms. Do not answer or solve the question. Return only the requested translations."},
            {"role": "user", "content": json.dumps({"source_language": "English", "languages": languages, "question": source}, ensure_ascii=False)},
        ]
        structured_format = {"name": "question_translations", "strict": True, "schema": schema}
        with httpx.Client(headers={"Authorization": f"Bearer {api_key}"}, timeout=45.0) as client:
            response = client.post(
                "https://api.openai.com/v1/responses",
                json={
                    "model": model,
                    "store": False,
                    "input": messages,
                    "text": {"format": {"type": "json_schema", **structured_format}},
                },
            )
            response.raise_for_status()
            payload = response.json()
        output = _extract_openai_output_text(payload)
        translations = json.loads(output)
    except httpx.HTTPStatusError as exc:
        # Some accounts/models expose structured JSON more reliably through
        # Chat Completions. Keep this as a compatibility fallback before
        # showing the examiner an error.
        try:
            with httpx.Client(headers={"Authorization": f"Bearer {api_key}"}, timeout=45.0) as client:
                fallback = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    json={
                        "model": os.environ.get("QUESTION_TRANSLATION_MODEL", "gpt-4o-mini"),
                        "messages": messages,
                        "response_format": {"type": "json_schema", "json_schema": structured_format},
                    },
                )
                fallback.raise_for_status()
                translations = json.loads(_extract_openai_output_text(fallback.json()))
        except httpx.HTTPStatusError as fallback_exc:
            raise HTTPException(status_code=502, detail=_safe_openai_error(fallback_exc)) from fallback_exc
        except (KeyError, StopIteration, ValueError) as fallback_exc:
            raise HTTPException(status_code=502, detail="OpenAI returned an unexpected translation response. Please try again.") from fallback_exc
    except (httpx.HTTPError, KeyError, StopIteration, ValueError) as exc:
        # Last compatibility fallback for unusual Responses API body shapes.
        try:
            with httpx.Client(headers={"Authorization": f"Bearer {api_key}"}, timeout=45.0) as client:
                fallback = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    json={
                        "model": os.environ.get("QUESTION_TRANSLATION_MODEL", "gpt-4o-mini"),
                        "messages": messages,
                        "response_format": {"type": "json_schema", "json_schema": structured_format},
                    },
                )
                fallback.raise_for_status()
                translations = json.loads(_extract_openai_output_text(fallback.json()))
        except httpx.HTTPStatusError as fallback_exc:
            raise HTTPException(status_code=502, detail=_safe_openai_error(fallback_exc)) from fallback_exc
        except (httpx.HTTPError, KeyError, StopIteration, ValueError) as fallback_exc:
            raise HTTPException(status_code=502, detail="OpenAI could not generate translations. Please try again.") from fallback_exc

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
