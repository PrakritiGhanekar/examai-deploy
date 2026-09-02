"""
The seed bank is what every exam is built from, so it is checked as data:
enough questions, of the right shapes, with the model answers the Weeks 3-4
marking will grade against.
"""

import pytest

from app.models import Difficulty, Exam, Question, QuestionType, Role, User
from app.paper import generate_paper
from app.schemas import STANDARD_PAPER_SIZE, STANDARD_TYPE_MIX
from app.seed_questions import QUESTIONS, seed_questions

SUBJECTS = ["Python", "Java", "Computer Networks", "DBMS"]


@pytest.fixture()
def seeded(db_session):
    counts = seed_questions(db_session)
    return counts


# ---------------------------------------------------------------------------
# The data itself
# ---------------------------------------------------------------------------

def test_all_four_subjects_are_present():
    assert sorted(QUESTIONS) == sorted(SUBJECTS)


@pytest.mark.parametrize("subject", SUBJECTS)
def test_subject_has_more_questions_than_one_exam_needs(subject):
    """
    An exam draws 20. A bank of exactly 20 would hand every student the same
    paper, so the margin is the point, not an accident.
    """
    assert len(QUESTIONS[subject]) >= 30


@pytest.mark.parametrize("subject", SUBJECTS)
def test_subject_can_fill_a_standard_paper_of_every_type(subject):
    counts = {}
    for spec in QUESTIONS[subject]:
        counts[spec["question_type"]] = counts.get(spec["question_type"], 0) + 1
    for qtype, needed in STANDARD_TYPE_MIX.items():
        assert counts.get(qtype, 0) >= needed, f"{subject} has too few {qtype.value}"


@pytest.mark.parametrize("subject", SUBJECTS)
def test_subject_spans_all_three_difficulties(subject):
    difficulties = {spec["difficulty"] for spec in QUESTIONS[subject]}
    assert difficulties == set(Difficulty)


@pytest.mark.parametrize("subject", SUBJECTS)
def test_every_mcq_has_four_options_and_exactly_one_correct(subject):
    for spec in QUESTIONS[subject]:
        if spec["question_type"] != QuestionType.mcq:
            continue
        options = spec["options"]
        assert len(options) == 4, spec["prompt"]
        assert sum(1 for o in options if o["is_correct"]) == 1, spec["prompt"]


@pytest.mark.parametrize("subject", SUBJECTS)
def test_every_subjective_question_has_a_model_answer(subject):
    """Without one, the AI marking in Weeks 3-4 has nothing to grade against."""
    for spec in QUESTIONS[subject]:
        if spec["question_type"] in (QuestionType.short_answer, QuestionType.long_answer):
            assert spec.get("model_answer", "").strip(), spec["prompt"]


@pytest.mark.parametrize("subject", SUBJECTS)
def test_marks_are_scaled_by_type(subject):
    for spec in QUESTIONS[subject]:
        marks = spec["max_marks"]
        if spec["question_type"] == QuestionType.mcq:
            assert marks == 1
        elif spec["question_type"] == QuestionType.short_answer:
            assert 3 <= marks <= 5
        else:
            assert 8 <= marks <= 10


@pytest.mark.parametrize("subject", SUBJECTS)
def test_prompts_are_unique_within_a_subject(subject):
    prompts = [spec["prompt"] for spec in QUESTIONS[subject]]
    assert len(set(prompts)) == len(prompts)


# ---------------------------------------------------------------------------
# Insertion
# ---------------------------------------------------------------------------

def test_seeding_inserts_every_subject(db_session, seeded):
    assert all(count == len(QUESTIONS[subject]) for subject, count in seeded.items())
    for subject in SUBJECTS:
        assert db_session.query(Question).filter(Question.subject == subject).count() == 30


def test_seeded_mcqs_get_their_options(db_session, seeded):
    mcq = (
        db_session.query(Question)
        .filter(Question.subject == "Python", Question.question_type == QuestionType.mcq)
        .first()
    )
    assert len(mcq.options) == 4
    assert sum(1 for o in mcq.options if o.is_correct) == 1


def test_seeding_twice_inserts_nothing_the_second_time(db_session):
    seed_questions(db_session)
    before = db_session.query(Question).count()

    second = seed_questions(db_session)
    assert all(count == 0 for count in second.values())
    assert db_session.query(Question).count() == before


def test_a_populated_subject_is_skipped_but_others_are_not(db_session):
    db_session.add(
        Question(
            subject="Python",
            question_type=QuestionType.mcq,
            difficulty=Difficulty.easy,
            prompt="Pre-existing question",
            max_marks=1,
        )
    )
    db_session.commit()

    counts = seed_questions(db_session)
    assert counts["Python"] == 0
    assert counts["Java"] == 30
    assert db_session.query(Question).filter(Question.subject == "Python").count() == 1


def test_questions_are_attributed_to_an_admin_when_one_exists(db_session, seed_users):
    seed_questions(db_session)
    question = db_session.query(Question).filter(Question.subject == "DBMS").first()
    assert question.created_by == seed_users["admin"].id


def test_seeding_works_with_no_users_at_all(db_session):
    """created_by is nullable, so an empty user table must not break the seed."""
    assert db_session.query(User).count() == 0
    seed_questions(db_session)
    assert db_session.query(Question).filter(Question.created_by.is_(None)).count() > 0


# ---------------------------------------------------------------------------
# The bank is actually usable as an exam
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("subject", SUBJECTS)
def test_a_standard_20_question_paper_can_be_drawn(db_session, seeded, subject):
    exam = Exam(
        title=f"{subject} — Standard",
        subject=subject,
        duration_minutes=60,
        randomize_questions=True,
        standard_paper=True,
        selection_rules={"question_type": {t.value: c for t, c in STANDARD_TYPE_MIX.items()}},
    )
    db_session.add(exam)
    db_session.commit()

    paper = generate_paper(db_session, exam, student_id=1)
    assert len(paper) == STANDARD_PAPER_SIZE
    drawn = {}
    for question in paper:
        drawn[question.question_type] = drawn.get(question.question_type, 0) + 1
    assert drawn == STANDARD_TYPE_MIX


def test_two_students_get_different_papers_from_the_same_bank(db_session, seeded):
    exam = Exam(
        title="Python — Standard",
        subject="Python",
        duration_minutes=60,
        randomize_questions=True,
        standard_paper=True,
        selection_rules={"question_type": {t.value: c for t, c in STANDARD_TYPE_MIX.items()}},
    )
    db_session.add(exam)
    db_session.commit()

    first = [q.id for q in generate_paper(db_session, exam, student_id=1)]
    second = [q.id for q in generate_paper(db_session, exam, student_id=2)]
    assert first != second
