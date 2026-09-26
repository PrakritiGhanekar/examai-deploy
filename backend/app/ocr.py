"""
Text extraction from handwritten answer images.

OCR output is treated as a reading aid, not as the answer. It is shown to the
examiner beside the original image, and it is what the LLM grader reads when
there is no typed text — but every handwritten answer goes to a person
regardless of how confident the engine was. Handwriting recognition is not
reliable enough to mark someone's paper on, and a candidate whose writing is
merely untidy must not lose marks to a transcription error.

Two engines sit behind one interface, chosen by OCR_ENGINE:
  tesseract      - local, free, no data leaves the machine
  google_vision  - hosted, markedly better on cursive, sends the image to Google
  stub (default) - returns nothing, so the pipeline runs with neither installed

The default being the stub is intentional. Sending candidate scripts to a
third-party API should be a decision someone makes explicitly.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Optional, Protocol

from sqlalchemy.orm import Session

from . import models
from .object_storage import materialized_path

logger = logging.getLogger(__name__)

# Tesseract reports per-word confidence 0-100; words below this are usually
# noise picked out of paper texture or ruled lines.
MIN_WORD_CONFIDENCE = 40.0


@dataclass
class OcrResult:
    text: str
    confidence: float  # 0.0-1.0, mean over accepted words
    engine: str

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


class OcrEngine(Protocol):
    name: str

    def extract(self, image_path: str) -> OcrResult: ...


class StubOcrEngine:
    """
    Extracts nothing and says so honestly with zero confidence.

    This is not a placeholder to be filled in later: it is the correct
    behaviour when no engine is configured. Every handwritten answer already
    routes to the examiner, so an absent OCR layer costs a convenience, not a
    mark.
    """

    name = "stub"

    def extract(self, image_path: str) -> OcrResult:
        return OcrResult(text="", confidence=0.0, engine=self.name)


class TesseractEngine:
    """Local Tesseract via pytesseract."""

    name = "tesseract"

    def __init__(self, lang: str = "eng"):
        try:
            import pytesseract  # noqa: PLC0415 - optional dependency
            from PIL import Image  # noqa: PLC0415
        except ImportError as exc:  # pragma: no cover - depends on the deployment
            raise RuntimeError(
                "OCR_ENGINE=tesseract requires pytesseract, Pillow, and the "
                "tesseract binary on PATH."
            ) from exc
        self._pytesseract = pytesseract
        self._Image = Image
        self._lang = lang

    def extract(self, image_path: str) -> OcrResult:
        from PIL import ImageOps

        image = self._Image.open(image_path)
        # Greyscale plus autocontrast recovers a surprising amount from a phone
        # photo taken under a desk lamp, which is the realistic input here.
        image = ImageOps.autocontrast(ImageOps.grayscale(image))

        data = self._pytesseract.image_to_data(
            image,
            lang=self._lang,
            output_type=self._pytesseract.Output.DICT,
        )

        words, confidences = [], []
        for word, conf in zip(data.get("text", []), data.get("conf", [])):
            try:
                confidence = float(conf)
            except (TypeError, ValueError):
                continue
            if word.strip() and confidence >= MIN_WORD_CONFIDENCE:
                words.append(word.strip())
                confidences.append(confidence)

        mean_confidence = (sum(confidences) / len(confidences) / 100.0) if confidences else 0.0
        return OcrResult(text=" ".join(words), confidence=round(mean_confidence, 3), engine=self.name)


class GoogleVisionEngine:
    """
    Google Cloud Vision document text detection.

    DOCUMENT_TEXT_DETECTION is used rather than TEXT_DETECTION because it is
    the model tuned for dense handwriting on a page, which is what an answer
    script is.
    """

    name = "google_vision"

    def __init__(self):
        try:
            from google.cloud import vision  # noqa: PLC0415 - optional dependency
        except ImportError as exc:  # pragma: no cover - depends on the deployment
            raise RuntimeError(
                "OCR_ENGINE=google_vision requires google-cloud-vision and "
                "GOOGLE_APPLICATION_CREDENTIALS."
            ) from exc
        self._vision = vision
        self._client = vision.ImageAnnotatorClient()

    def extract(self, image_path: str) -> OcrResult:
        with open(image_path, "rb") as handle:
            image = self._vision.Image(content=handle.read())

        response = self._client.document_text_detection(image=image)
        if response.error.message:
            raise RuntimeError(f"Cloud Vision error: {response.error.message}")

        annotation = response.full_text_annotation
        text = (annotation.text or "").strip()

        # Vision reports confidence per detected block; the page-level number
        # is the mean, which is the closest equivalent to Tesseract's.
        confidences = [
            block.confidence
            for page in annotation.pages
            for block in page.blocks
            if block.confidence
        ]
        mean_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        return OcrResult(text=text, confidence=round(float(mean_confidence), 3), engine=self.name)


def get_engine() -> OcrEngine:
    choice = os.environ.get("OCR_ENGINE", "stub").lower()
    try:
        if choice == "tesseract":
            return TesseractEngine(lang=os.environ.get("OCR_LANG", "eng"))
        if choice == "google_vision":
            return GoogleVisionEngine()
    except RuntimeError:
        # A misconfigured engine degrades to no OCR rather than taking down
        # submission. The examiner still gets the image.
        logger.exception("OCR engine %r unavailable; falling back to stub.", choice)
    return StubOcrEngine()


def run_ocr_on_answer(
    db: Session,
    answer: models.Answer,
    engine: Optional[OcrEngine] = None,
) -> Optional[OcrResult]:
    """
    Transcribe one uploaded answer image and record the result on the answer.

    Always routes the answer to the examiner queue afterwards — with reason
    `handwritten` when text came back, `ocr_failed` when it did not, so the
    queue can show "unreadable, open the image" as its own state.
    """
    engine = engine or get_engine()
    with materialized_path(answer.image_answer_url or "") as path:
        if path is None:
            return None
        try:
            result = engine.extract(path)
        except Exception:  # noqa: BLE001 - engine failures must not block submission
            logger.exception("OCR failed for answer %s", answer.id)
            result = OcrResult(
                text="", confidence=0.0, engine=getattr(engine, "name", "unknown")
            )

    answer.ocr_text = result.text or None
    answer.ocr_confidence = result.confidence
    answer.ocr_engine = result.engine
    answer.review_reason = (
        models.ReviewReason.ocr_failed if result.is_empty else models.ReviewReason.handwritten
    )
    db.commit()
    return result


def run_ocr_for_session(db: Session, session: models.ExamSession) -> int:
    """Transcribe every image answer in a sitting. Returns how many were read."""
    engine = get_engine()
    answers = (
        db.query(models.Answer)
        .filter(
            models.Answer.session_id == session.id,
            models.Answer.image_answer_url.isnot(None),
            models.Answer.ocr_text.is_(None),
        )
        .all()
    )

    read = 0
    for answer in answers:
        result = run_ocr_on_answer(db, answer, engine)
        if result and not result.is_empty:
            read += 1
    return read
