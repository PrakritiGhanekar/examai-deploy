"""
Rules for recording a candidate's answer.

Both the batch autosave and the per-question save go through here. They are
two different write patterns over the same constraints — which options exist,
whether a single-choice question got one tick, whether the prose is inside its
word limit — and the moment those constraints live in two routers they start
disagreeing about what a word is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence

from sqlalchemy.orm import Session

from . import models

# A word is a run of letters, digits or apostrophes. Hyphenated compounds
# count as one word, matching how the counter under the textarea reads to a
# candidate; "well-structured" is one word to a person writing an essay.
_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-]*")


class AnswerRejected(Exception):
    """Raised for anything the router turns into a 422, carrying the message."""


def count_words(text: Optional[str]) -> int:
    if not text:
        return 0
    return len(_WORD_RE.findall(text))


@dataclass
class ValidatedAnswer:
    question_id: int
    selected_option_ids: Optional[List[int]]
    text_answer: Optional[str]
    word_count: Optional[int]


def validate_answer(
    question: models.Question,
    *,
    selected_option_ids: Optional[Sequence[int]],
    text_answer: Optional[str],
) -> ValidatedAnswer:
    """
    Check one answer against its question. Raises AnswerRejected on anything
    the candidate's client should not have been able to send.
    """
    option_ids = list(selected_option_ids) if selected_option_ids else None

    if option_ids:
        valid = {option.id for option in question.options}
        stray = sorted(set(option_ids) - valid)
        if stray:
            raise AnswerRejected(
                f"option_id(s) {stray} do not belong to question {question.id}."
            )
        if question.question_type == models.QuestionType.mcq and len(set(option_ids)) > 1:
            raise AnswerRejected(
                f"Question {question.id} is single-choice; only one option may be selected."
            )
        if question.question_type not in (
            models.QuestionType.mcq,
            models.QuestionType.multi_select,
        ):
            raise AnswerRejected(
                f"Question {question.id} does not take option selections."
            )

    words = None
    if text_answer is not None:
        if question.question_type not in (
            models.QuestionType.short_answer,
            models.QuestionType.long_answer,
        ):
            raise AnswerRejected(f"Question {question.id} does not take a text answer.")
        words = count_words(text_answer)
        limit = question.word_limit
        if limit and words > limit:
            # Refused rather than truncated. Silently cutting an answer at the
            # limit would mark a candidate down for a sentence they believed
            # they had written; the client shows the count and can stop them
            # before they get here.
            raise AnswerRejected(
                f"Answer to question {question.id} is {words} words; the limit is {limit}."
            )

    return ValidatedAnswer(
        question_id=question.id,
        selected_option_ids=option_ids,
        text_answer=text_answer,
        word_count=words,
    )


def get_or_create(db: Session, session_id: int, question_id: int) -> models.Answer:
    answer = (
        db.query(models.Answer)
        .filter(
            models.Answer.session_id == session_id,
            models.Answer.question_id == question_id,
        )
        .first()
    )
    if answer is None:
        answer = models.Answer(session_id=session_id, question_id=question_id)
        db.add(answer)
    return answer


def apply(answer: models.Answer, validated: ValidatedAnswer) -> models.Answer:
    """
    Write a validated answer onto its row.

    Only the fields the caller actually sent are touched, so saving a text
    answer cannot wipe an image uploaded for the same question, and a
    re-selected option cannot clear prose the candidate typed first.
    """
    if validated.selected_option_ids is not None:
        answer.selected_option_ids = validated.selected_option_ids
    if validated.text_answer is not None:
        answer.text_answer = validated.text_answer
        answer.word_count = validated.word_count
    return answer
