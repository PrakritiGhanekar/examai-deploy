"""
LLM-assisted marking of short and long answers.

The pipeline produces a *suggestion*, never a mark. Each graded answer comes
back with a score, a short justification, and an itemised list of the key
concepts the model found and the ones it did not, and lands in the examiner
queue as `ai_suggested`. final_score is only ever written by an examiner. That
is a deliberate constraint rather than caution about model quality: a candidate
contesting a mark has to be able to be answered by a person who owns it.

Two graders are provided behind one interface. OpenAIGrader calls a hosted
model; HeuristicGrader is a deterministic offline scorer used by the tests and
by the demo seed, so the review screens can be driven end to end with no API
key and no network. Which one runs is decided by configuration, not by imports
scattered through the routers.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import List, Optional, Protocol

import httpx
from sqlalchemy.orm import Session, joinedload

from . import models
from .auth import utcnow

logger = logging.getLogger(__name__)

# Below this, the model is telling us it is guessing; the answer is tagged
# low_confidence so the queue can surface it before the rest.
LOW_CONFIDENCE_THRESHOLD = 0.55

GRADING_SYSTEM_PROMPT = """\
You are assisting a human examiner. You do not assign final marks; you propose \
a score the examiner will accept or change.

Mark the candidate's answer against the model answer and the list of key \
concepts. Award marks for substance, not for wording: a concept expressed in \
different words from the model answer still counts as matched. Do not deduct \
for spelling, grammar or handwriting. Do not reward length.

Respond with JSON only, matching this shape exactly:
{
  "score": <number between 0 and max_marks>,
  "justification": "<two sentences at most, addressed to the examiner>",
  "concepts_matched": ["<key concept the answer covered>", ...],
  "concepts_missed": ["<key concept the answer did not cover>", ...],
  "confidence": <number between 0 and 1>
}

Set confidence below 0.5 when the answer is ambiguous, illegible, off-topic, \
or when the model answer does not settle whether it is right.\
"""


@dataclass
class GradeSuggestion:
    """One model's proposed mark for one answer."""

    score: float
    justification: str
    concepts_matched: List[str] = field(default_factory=list)
    concepts_missed: List[str] = field(default_factory=list)
    confidence: float = 0.0
    model_name: str = "unknown"

    def clamped(self, max_marks: float) -> "GradeSuggestion":
        """
        A model that returns 7 out of 5 is not given the benefit of the doubt.
        Clamping here rather than at the database boundary keeps the invalid
        number out of the suggestion an examiner reads.
        """
        self.score = max(0.0, min(float(self.score), float(max_marks)))
        self.confidence = max(0.0, min(float(self.confidence), 1.0))
        return self


class SubjectiveGrader(Protocol):
    name: str

    def grade(
        self,
        *,
        prompt: str,
        model_answer: Optional[str],
        key_concepts: List[str],
        student_answer: str,
        max_marks: float,
    ) -> GradeSuggestion: ...


# ---------------------------------------------------------------------------
# Offline grader
# ---------------------------------------------------------------------------

_WORD_RE = re.compile(r"[a-z0-9']+")
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "it", "that",
    "this", "for", "on", "as", "be", "by", "with", "which", "from", "at", "we",
}


def _tokens(text: str) -> set:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS and len(w) > 2}


class HeuristicGrader:
    """
    Deterministic concept-overlap scorer. Not a substitute for a model — it
    cannot recognise a correct idea phrased in unfamiliar words — but it
    produces the same shaped suggestion without a network call, which is what
    makes the review pipeline testable and the demo reproducible.
    """

    name = "heuristic-offline"

    def grade(
        self,
        *,
        prompt: str,
        model_answer: Optional[str],
        key_concepts: List[str],
        student_answer: str,
        max_marks: float,
    ) -> GradeSuggestion:
        answer_tokens = _tokens(student_answer)

        concepts = list(key_concepts or [])
        if not concepts and model_answer:
            # No explicit concept list: fall back to the model answer's own
            # sentences, so a question authored without concepts still gets a
            # breakdown rather than a bare number.
            concepts = [s.strip() for s in re.split(r"[.;]", model_answer) if len(s.strip()) > 12][:5]

        if not concepts:
            return GradeSuggestion(
                score=0.0,
                justification="No model answer or key concepts on file; this answer needs marking from scratch.",
                confidence=0.0,
                model_name=self.name,
            ).clamped(max_marks)

        matched, missed = [], []
        for concept in concepts:
            concept_tokens = _tokens(concept)
            if not concept_tokens:
                continue
            overlap = len(concept_tokens & answer_tokens) / len(concept_tokens)
            (matched if overlap >= 0.5 else missed).append(concept)

        total = len(matched) + len(missed)
        fraction = (len(matched) / total) if total else 0.0
        score = round(max_marks * fraction, 2)

        # Overlap sitting near the decision boundary is exactly the case a
        # person should look at, so it is reported as low confidence.
        confidence = 0.85 if fraction in (0.0, 1.0) else 0.6 if total >= 3 else 0.45

        return GradeSuggestion(
            score=score,
            justification=(
                f"Covered {len(matched)} of {total} key concepts. "
                + ("Nothing substantive missing." if not missed else f"Did not address: {', '.join(missed[:3])}.")
            ),
            concepts_matched=matched,
            concepts_missed=missed,
            confidence=confidence,
            model_name=self.name,
        ).clamped(max_marks)


# ---------------------------------------------------------------------------
# Hosted grader
# ---------------------------------------------------------------------------

class OpenAIGrader:
    """
    Calls the Responses API with strict Structured Outputs.

    httpx is already a direct application dependency, so production grading
    does not silently fail because an optional SDK was never installed. The
    response is constrained to the exact grading contract and store=False is
    explicit because candidate answers should not be retained as API state.
    """

    def __init__(
        self,
        model: str = "gpt-4o",
        api_key: Optional[str] = None,
        timeout: float = 30.0,
        http_client: Optional[httpx.Client] = None,
    ):
        key = api_key or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("LLM_GRADER=openai requires OPENAI_API_KEY to be set.")

        self._client = http_client or httpx.Client(
            base_url="https://api.openai.com",
            headers={"Authorization": f"Bearer {key}"},
            timeout=timeout,
        )
        self.name = model

    @staticmethod
    def _output_text(payload: dict) -> str:
        for item in payload.get("output", []):
            if item.get("type") != "message":
                continue
            for content in item.get("content", []):
                if content.get("type") == "output_text" and content.get("text"):
                    return str(content["text"])
        raise RuntimeError("OpenAI grading response contained no structured output.")

    def grade(
        self,
        *,
        prompt: str,
        model_answer: Optional[str],
        key_concepts: List[str],
        student_answer: str,
        max_marks: float,
    ) -> GradeSuggestion:
        user_payload = json.dumps(
            {
                "question": prompt,
                "model_answer": model_answer or "(none supplied)",
                "key_concepts": key_concepts or [],
                "max_marks": max_marks,
                "candidate_answer": student_answer,
            },
            ensure_ascii=False,
        )

        response = self._client.post(
            "/v1/responses",
            json={
                "model": self.name,
                "store": False,
                "temperature": 0,
                "input": [
                    {"role": "system", "content": GRADING_SYSTEM_PROMPT},
                    {"role": "user", "content": user_payload},
                ],
                "text": {
                    "format": {
                        "type": "json_schema",
                        "name": "grade_suggestion",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "score": {"type": "number"},
                                "justification": {"type": "string"},
                                "concepts_matched": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                                "concepts_missed": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                                "confidence": {"type": "number"},
                            },
                            "required": [
                                "score",
                                "justification",
                                "concepts_matched",
                                "concepts_missed",
                                "confidence",
                            ],
                            "additionalProperties": False,
                        },
                    }
                },
            },
        )
        response.raise_for_status()
        raw = self._output_text(response.json())
        data = json.loads(raw)

        return GradeSuggestion(
            score=float(data.get("score", 0.0)),
            justification=str(data.get("justification", "")).strip(),
            concepts_matched=list(data.get("concepts_matched", [])),
            concepts_missed=list(data.get("concepts_missed", [])),
            confidence=float(data.get("confidence", 0.0)),
            model_name=self.name,
        ).clamped(max_marks)


def get_grader() -> SubjectiveGrader:
    """
    Resolve the configured grader. Defaults to the offline one: a missing
    environment variable should degrade to a suggestion an examiner can
    correct, not to a stack trace at submission time.
    """
    choice = os.environ.get("LLM_GRADER", "heuristic").lower()
    if choice == "openai":
        return OpenAIGrader(model=os.environ.get("LLM_GRADER_MODEL", "gpt-4o"))
    return HeuristicGrader()


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def _gradable_text(answer: models.Answer) -> Optional[str]:
    """
    What the grader should read. For a handwritten answer that is the OCR
    output, and only when OCR actually produced something — sending an empty
    string would return a confident zero for a page the pipeline simply failed
    to read.
    """
    if answer.text_answer and answer.text_answer.strip():
        return answer.text_answer.strip()
    if answer.ocr_text and answer.ocr_text.strip():
        return answer.ocr_text.strip()
    return None


def grade_session_subjective(
    db: Session,
    session: models.ExamSession,
    grader: Optional[SubjectiveGrader] = None,
) -> int:
    """
    Run every pending subjective answer in one sitting past the grader.

    Returns how many answers received a suggestion. Answers an examiner has
    already marked are skipped, and a grader failure on one answer leaves that
    answer pending rather than aborting the sitting — one bad response must not
    cost the other nineteen their suggestions.
    """
    grader = grader or get_grader()

    exam_questions = {
        eq.question_id: eq
        for eq in db.query(models.ExamQuestion)
        .options(joinedload(models.ExamQuestion.question))
        .filter(models.ExamQuestion.exam_id == session.exam_id)
        .all()
    }

    pending = (
        db.query(models.Answer)
        .filter(
            models.Answer.session_id == session.id,
            models.Answer.grading_status == models.GradingStatus.pending,
        )
        .all()
    )

    graded = 0
    for answer in pending:
        exam_question = exam_questions.get(answer.question_id)
        if exam_question is None:
            continue
        question = exam_question.question
        if question.question_type not in (
            models.QuestionType.short_answer,
            models.QuestionType.long_answer,
            models.QuestionType.image_upload,
        ):
            continue

        text = _gradable_text(answer)
        if text is None:
            # Nothing legible to grade. It still belongs in the queue, marked
            # so the examiner knows to open the original image.
            answer.review_reason = models.ReviewReason.ocr_failed
            continue

        from .scoring import marks_for  # local import: scoring imports nothing from here

        try:
            suggestion = grader.grade(
                prompt=question.prompt,
                model_answer=question.model_answer,
                key_concepts=list(question.key_concepts or []),
                student_answer=text,
                max_marks=marks_for(exam_question),
            )
        except Exception:  # noqa: BLE001 - any grader failure is non-fatal
            logger.exception("Subjective grading failed for answer %s", answer.id)
            answer.review_reason = models.ReviewReason.low_confidence
            continue

        answer.ai_score = suggestion.score
        answer.ai_feedback = suggestion.justification
        answer.ai_confidence = suggestion.confidence
        answer.ai_model = suggestion.model_name
        answer.ai_graded_at = utcnow()
        answer.ai_concept_breakdown = {
            "matched": suggestion.concepts_matched,
            "missed": suggestion.concepts_missed,
        }
        answer.grading_status = models.GradingStatus.ai_suggested

        if question.question_type == models.QuestionType.image_upload:
            answer.review_reason = models.ReviewReason.handwritten
        elif suggestion.confidence < LOW_CONFIDENCE_THRESHOLD:
            answer.review_reason = models.ReviewReason.low_confidence
        else:
            answer.review_reason = models.ReviewReason.subjective

        graded += 1

    db.commit()
    return graded
