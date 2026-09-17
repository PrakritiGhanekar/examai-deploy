"""
The platform's question bank: four subjects, four answerable types, fifteen
questions of each.

Run it with --reset to clear what is there first:

    python -m app.seed_question_bank --reset

Why a module rather than a pile of API calls: the bank is the thing every
other screen is demonstrated against, so it has to be reproducible. Anyone
cloning this repo runs one command and gets the same 240 questions, rather
than whatever happened to be typed into a running server.

Each question carries what the marking pipeline actually needs:

  * mcq            - four options, exactly one correct, and a negative mark
  * short_answer   - a model answer, key concepts, and a word limit
  * long_answer    - the same, with room to argue
  * image_upload   - a model answer for the examiner to mark the photo against

key_concepts is the field that earns its place: the LLM grader reports which
of them an answer covered, which is what turns a suggested score into a
breakdown an examiner can check rather than a number they have to trust.
"""

from __future__ import annotations

import argparse
import sys
from typing import Dict, List

from sqlalchemy import delete

from .database import SessionLocal
from .models import (
    Answer,
    Difficulty,
    Exam,
    ExamQuestion,
    ExamSession,
    Option,
    ProctorEvent,
    Question,
    QuestionType,
    Result,
    User,
)

SUBJECTS = ["DBMS", "Python", "Java", "Computer Networks"]

PER_TYPE = 15

# Marks and penalties per type, stated once.
SHAPE = {
    QuestionType.mcq: {"marks": 2.0, "negative": 0.5, "words": None},
    QuestionType.short_answer: {"marks": 4.0, "negative": 0.0, "words": 80},
    QuestionType.long_answer: {"marks": 8.0, "negative": 0.0, "words": 300},
    QuestionType.image_upload: {"marks": 6.0, "negative": 0.0, "words": None},
}

# Difficulty cycles so every subject has an easy/medium/hard spread rather
# than fifteen questions that all sit at the same level.
DIFFICULTY_CYCLE = [Difficulty.easy, Difficulty.medium, Difficulty.hard]


def _difficulty_for(index: int) -> Difficulty:
    return DIFFICULTY_CYCLE[index % len(DIFFICULTY_CYCLE)]


def _balance_correct_position(options: List[str], correct: int, index: int) -> tuple:
    """
    Move the correct option to a position that cycles A, B, C, D.

    Written naturally, a question's correct answer lands wherever the author
    happened to put it, and authors cluster: the first draft of this bank had
    46 of its 60 correct answers at option B, so a candidate could pass every
    multiple-choice question by always picking B without reading one of them.

    A swap rather than a shuffle, so the options a reader expects to see in
    order — O(1), O(log n), O(n) — mostly stay in order. Deterministic, so
    re-seeding produces the same paper rather than a different one each time.
    """
    target = index % len(options)
    swapped = list(options)
    swapped[target], swapped[correct] = swapped[correct], swapped[target]
    return swapped, target


def build_questions(bank: Dict[str, Dict[str, List]]) -> List[Question]:
    """
    Turn the declarative data below into Question rows with their options.

    Raises rather than silently producing a thin bank: a subject that is one
    question short would only show up later as "Fill a standard 20" refusing,
    with nothing to say why.
    """
    built: List[Question] = []

    for subject in SUBJECTS:
        if subject not in bank:
            raise ValueError(f"No questions defined for {subject}.")

        for type_key, question_type in (
            ("mcq", QuestionType.mcq),
            ("short", QuestionType.short_answer),
            ("long", QuestionType.long_answer),
            ("image", QuestionType.image_upload),
        ):
            rows = bank[subject].get(type_key, [])
            if len(rows) < PER_TYPE:
                raise ValueError(
                    f"{subject}/{type_key} has {len(rows)} questions; {PER_TYPE} are required."
                )

            shape = SHAPE[question_type]
            for index, row in enumerate(rows[:PER_TYPE]):
                question = Question(
                    subject=subject,
                    topic=row.get("topic"),
                    question_type=question_type,
                    difficulty=_difficulty_for(index),
                    prompt=row["prompt"],
                    max_marks=shape["marks"],
                    negative_marks=shape["negative"],
                    model_answer=row.get("answer"),
                    key_concepts=row.get("concepts"),
                    word_limit=shape["words"] if question_type in (
                        QuestionType.short_answer,
                        QuestionType.long_answer,
                    ) else None,
                )
                if question_type == QuestionType.mcq:
                    texts, correct = _balance_correct_position(
                        row["options"], row["correct"], index
                    )
                    question.options = [
                        Option(text=text, is_correct=(i == correct))
                        for i, text in enumerate(texts)
                    ]
                built.append(question)

    return built


def reset(db) -> None:
    """
    Clear the bank and everything that references it.

    Questions cannot be deleted while exam_questions and answers point at
    them, so those go first, and with them the sittings and results they
    belong to. This is destructive and deliberately explicit: it is behind a
    flag, and it leaves users and registration codes alone so nobody has to
    sign up again.
    """
    for model in (ProctorEvent, Answer, Result, ExamSession, ExamQuestion, Exam, Option, Question):
        db.execute(delete(model))
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the ExamAI question bank.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete every existing question, exam and sitting first.",
    )
    args = parser.parse_args()

    from .question_bank_data import BANK

    questions = build_questions(BANK)

    db = SessionLocal()
    try:
        if args.reset:
            reset(db)
            print("Cleared the existing bank, exams and sittings.")
        elif db.query(Question).count():
            print(
                "The bank already has questions. Re-run with --reset to replace them.",
                file=sys.stderr,
            )
            raise SystemExit(1)

        db.add_all(questions)
        db.commit()

        print(f"Seeded {len(questions)} questions.")
        for subject in SUBJECTS:
            counts = {
                t.value: db.query(Question)
                .filter(Question.subject == subject, Question.question_type == t)
                .count()
                for t in (
                    QuestionType.mcq,
                    QuestionType.short_answer,
                    QuestionType.long_answer,
                    QuestionType.image_upload,
                )
            }
            print(f"  {subject:<20} " + "  ".join(f"{k}={v}" for k, v in counts.items()))
    finally:
        db.close()


if __name__ == "__main__":
    main()
