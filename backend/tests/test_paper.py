import os
import subprocess
import sys

import pytest

from app.models import Difficulty, Exam, ExamQuestion, Question, QuestionType
from app.paper import PaperGenerationError, generate_paper, paper_seed

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SUBJECT = "Computer Science"
DRAWABLE_TYPES = (QuestionType.mcq, QuestionType.short_answer, QuestionType.long_answer)


def seed_bank(db_session, subject=SUBJECT, per_cell=3):
    """3 difficulties x 3 types x per_cell questions."""
    made = []
    for difficulty in Difficulty:
        for qtype in DRAWABLE_TYPES:
            for n in range(per_cell):
                question = Question(
                    subject=subject,
                    topic="Seeded",
                    question_type=qtype,
                    difficulty=difficulty,
                    prompt=f"{subject} / {difficulty.value} / {qtype.value} / {n}",
                    max_marks=1,
                )
                db_session.add(question)
                made.append(question)
    db_session.commit()
    return made


def make_exam(db_session, **overrides):
    config = dict(
        title="Randomised Exam",
        subject=SUBJECT,
        duration_minutes=60,
        randomize_questions=True,
        selection_rules={"difficulty": {"easy": 2}},
    )
    config.update(overrides)
    exam = Exam(**config)
    db_session.add(exam)
    db_session.commit()
    db_session.refresh(exam)
    return exam


def ids(paper):
    return [q.id for q in paper]


# ---------------------------------------------------------------------------
# Determinism — the property the spec asks to be tested
# ---------------------------------------------------------------------------

def test_same_student_gets_identical_paper_on_every_call(db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 3, "medium": 2}})

    first = ids(generate_paper(db_session, exam, student_id=42))
    for _ in range(5):
        assert ids(generate_paper(db_session, exam, student_id=42)) == first


def test_order_is_deterministic_not_just_the_question_set(db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 3, "medium": 3, "hard": 3}})

    first = ids(generate_paper(db_session, exam, student_id=7))
    second = ids(generate_paper(db_session, exam, student_id=7))
    assert first == second
    # A shuffle actually happened: ids are not simply ascending.
    assert first != sorted(first)


def test_different_students_get_different_papers(db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 2, "medium": 2}})

    papers = {student: tuple(ids(generate_paper(db_session, exam, student))) for student in range(1, 8)}
    assert len(set(papers.values())) > 1


def test_same_student_different_exam_gets_different_paper(db_session):
    seed_bank(db_session)
    rules = {"difficulty": {"easy": 2, "medium": 2}}
    exam_a = make_exam(db_session, selection_rules=rules)
    exam_b = make_exam(db_session, title="Second", selection_rules=rules)

    assert exam_a.id != exam_b.id
    paper_a = ids(generate_paper(db_session, exam_a, student_id=42))
    paper_b = ids(generate_paper(db_session, exam_b, student_id=42))
    assert paper_a != paper_b


def test_seed_is_stable_across_processes():
    """
    Guards the reason paper_seed uses sha256 rather than hash(): hash() is
    salted per process, so PYTHONHASHSEED would change every student's paper
    on each server restart.
    """
    code = "from app.paper import paper_seed; print(paper_seed(7, 42))"
    results = set()
    for hash_seed in ("0", "1", "12345", "random"):
        env = dict(os.environ, PYTHONHASHSEED=hash_seed)
        completed = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True, text=True, env=env, cwd=PROJECT_ROOT,
        )
        assert completed.returncode == 0, completed.stderr
        results.add(completed.stdout.strip())
    assert len(results) == 1, f"seed varied across processes: {results}"


def test_seed_differs_per_student_and_per_exam():
    assert paper_seed(1, 1) != paper_seed(1, 2)
    assert paper_seed(1, 1) != paper_seed(2, 1)
    assert paper_seed(1, 2) != paper_seed(2, 1)  # no accidental symmetry


# ---------------------------------------------------------------------------
# Selection rules are honoured
# ---------------------------------------------------------------------------

def test_difficulty_distribution_is_exact(db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 3, "medium": 2, "hard": 1}})

    paper = generate_paper(db_session, exam, student_id=1)
    assert len(paper) == 6
    counts = {d: sum(1 for q in paper if q.difficulty == d) for d in Difficulty}
    assert counts[Difficulty.easy] == 3
    assert counts[Difficulty.medium] == 2
    assert counts[Difficulty.hard] == 1


def test_question_type_distribution_is_exact(db_session):
    seed_bank(db_session)
    exam = make_exam(
        db_session,
        selection_rules={"question_type": {"mcq": 4, "long_answer": 2}},
    )
    paper = generate_paper(db_session, exam, student_id=1)
    assert len(paper) == 6
    assert sum(1 for q in paper if q.question_type == QuestionType.mcq) == 4
    assert sum(1 for q in paper if q.question_type == QuestionType.long_answer) == 2


def test_both_distributions_satisfied_together(db_session):
    seed_bank(db_session)
    exam = make_exam(
        db_session,
        selection_rules={
            "difficulty": {"easy": 3, "medium": 3},
            "question_type": {"mcq": 2, "short_answer": 2, "long_answer": 2},
        },
    )
    paper = generate_paper(db_session, exam, student_id=99)
    assert len(paper) == 6
    assert sum(1 for q in paper if q.difficulty == Difficulty.easy) == 3
    assert sum(1 for q in paper if q.difficulty == Difficulty.medium) == 3
    assert sum(1 for q in paper if q.question_type == QuestionType.mcq) == 2
    assert sum(1 for q in paper if q.question_type == QuestionType.short_answer) == 2
    assert sum(1 for q in paper if q.question_type == QuestionType.long_answer) == 2


def test_joint_distribution_stays_deterministic(db_session):
    seed_bank(db_session)
    exam = make_exam(
        db_session,
        selection_rules={
            "difficulty": {"easy": 2, "hard": 2},
            "question_type": {"mcq": 2, "long_answer": 2},
        },
    )
    first = ids(generate_paper(db_session, exam, student_id=5))
    assert ids(generate_paper(db_session, exam, student_id=5)) == first


def test_no_question_repeats_within_a_paper(db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 3, "medium": 3, "hard": 3}})
    paper = ids(generate_paper(db_session, exam, student_id=3))
    assert len(paper) == len(set(paper))


# ---------------------------------------------------------------------------
# Failure modes
# ---------------------------------------------------------------------------

def test_insufficient_bank_raises(db_session):
    seed_bank(db_session, per_cell=1)  # 3 easy questions exist
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 50}})

    with pytest.raises(PaperGenerationError, match="Not enough questions"):
        generate_paper(db_session, exam, student_id=1)


def test_infeasible_joint_distribution_raises(db_session):
    # Narrow bank: easy questions are all mcq, hard questions are all long_answer.
    for n in range(3):
        db_session.add(Question(subject="Narrow", topic="t", question_type=QuestionType.mcq,
                                difficulty=Difficulty.easy, prompt=f"easy mcq {n}", max_marks=1))
        db_session.add(Question(subject="Narrow", topic="t", question_type=QuestionType.long_answer,
                                difficulty=Difficulty.hard, prompt=f"hard long {n}", max_marks=1))
    db_session.commit()

    # Totals agree (2 == 2) so config validation passes, but no easy question
    # is a long_answer, so the joint draw is impossible.
    exam = make_exam(
        db_session,
        subject="Narrow",
        selection_rules={"difficulty": {"easy": 2}, "question_type": {"long_answer": 2}},
    )
    with pytest.raises(PaperGenerationError, match="cannot satisfy both distributions"):
        generate_paper(db_session, exam, student_id=1)


def test_pool_is_scoped_to_exam_subject(db_session):
    seed_bank(db_session, subject="Computer Science")
    exam = make_exam(db_session, subject="Physics", selection_rules={"difficulty": {"easy": 1}})

    with pytest.raises(PaperGenerationError, match="Not enough questions"):
        generate_paper(db_session, exam, student_id=1)


def test_empty_selection_rules_raises(db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={})
    with pytest.raises(PaperGenerationError, match="selection_rules are empty"):
        generate_paper(db_session, exam, student_id=1)


# ---------------------------------------------------------------------------
# Non-randomised exams
# ---------------------------------------------------------------------------

def test_fixed_exam_serves_attached_questions_in_order(db_session):
    bank = seed_bank(db_session, per_cell=1)
    exam = make_exam(db_session, randomize_questions=False, selection_rules=None)

    chosen = bank[:4]
    for position, question in enumerate(reversed(chosen)):
        db_session.add(ExamQuestion(exam_id=exam.id, question_id=question.id, order_index=position))
    db_session.commit()

    paper = ids(generate_paper(db_session, exam, student_id=1))
    assert paper == [q.id for q in reversed(chosen)]


def test_fixed_exam_is_identical_for_every_student(db_session):
    bank = seed_bank(db_session, per_cell=1)
    exam = make_exam(db_session, randomize_questions=False, selection_rules=None)
    for position, question in enumerate(bank[:3]):
        db_session.add(ExamQuestion(exam_id=exam.id, question_id=question.id, order_index=position))
    db_session.commit()

    papers = {student: tuple(ids(generate_paper(db_session, exam, student))) for student in range(1, 5)}
    assert len(set(papers.values())) == 1


# ---------------------------------------------------------------------------
# Preview endpoint
# ---------------------------------------------------------------------------

def test_preview_returns_paper(client, admin_headers, seed_users, db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 3}})
    student_id = seed_users["student"].id

    res = client.get(f"/exams/{exam.id}/paper/preview",
                     params={"student_id": student_id}, headers=admin_headers)
    assert res.status_code == 200, res.text
    assert len(res.json()) == 3


def test_preview_is_deterministic_over_http(client, admin_headers, seed_users, db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 3, "medium": 3}})
    student_id = seed_users["student"].id

    def fetch():
        res = client.get(f"/exams/{exam.id}/paper/preview",
                         params={"student_id": student_id}, headers=admin_headers)
        assert res.status_code == 200, res.text
        return [q["id"] for q in res.json()]

    assert fetch() == fetch() == fetch()


def test_student_cannot_preview_paper(client, student_headers, seed_users, db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 1}})
    res = client.get(f"/exams/{exam.id}/paper/preview",
                     params={"student_id": seed_users["student"].id}, headers=student_headers)
    assert res.status_code == 403


def test_preview_unknown_student_404(client, admin_headers, seed_users, db_session):
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 1}})
    res = client.get(f"/exams/{exam.id}/paper/preview",
                     params={"student_id": 999999}, headers=admin_headers)
    assert res.status_code == 404


def test_preview_rejects_non_student_id(client, admin_headers, seed_users, db_session):
    """An examiner id is not a valid student_id — papers are per student."""
    seed_bank(db_session)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 1}})
    res = client.get(f"/exams/{exam.id}/paper/preview",
                     params={"student_id": seed_users["examiner"].id}, headers=admin_headers)
    assert res.status_code == 404


def test_preview_unknown_exam_404(client, admin_headers, seed_users):
    res = client.get("/exams/999999/paper/preview",
                     params={"student_id": seed_users["student"].id}, headers=admin_headers)
    assert res.status_code == 404


def test_preview_reports_impossible_rules_as_409(client, admin_headers, seed_users, db_session):
    seed_bank(db_session, per_cell=1)
    exam = make_exam(db_session, selection_rules={"difficulty": {"easy": 50}})
    res = client.get(f"/exams/{exam.id}/paper/preview",
                     params={"student_id": seed_users["student"].id}, headers=admin_headers)
    assert res.status_code == 409
    assert "Not enough questions" in res.json()["detail"]


def test_joint_solver_finds_solutions_a_greedy_would_miss(db_session):
    """
    Bank shape:
        easy: 1 mcq, 2 long_answer
        hard: 2 mcq, 0 long_answer
    Asking for easy=2, hard=2 and mcq=2, long_answer=2 has exactly one answer:
    take both long_answers from easy and both mcqs from hard.

    A greedy that fills easy from the first available type takes the easy mcq
    first and then cannot finish, because hard has no long_answer to fall back
    on. The max-flow solver has to get this right.
    """
    def add(qtype, difficulty, count):
        for n in range(count):
            db_session.add(Question(
                subject="Tight", topic="t", question_type=qtype, difficulty=difficulty,
                prompt=f"{difficulty.value}-{qtype.value}-{n}", max_marks=1,
            ))

    add(QuestionType.mcq, Difficulty.easy, 1)
    add(QuestionType.long_answer, Difficulty.easy, 2)
    add(QuestionType.mcq, Difficulty.hard, 2)
    db_session.commit()

    exam = make_exam(
        db_session,
        subject="Tight",
        selection_rules={
            "difficulty": {"easy": 2, "hard": 2},
            "question_type": {"mcq": 2, "long_answer": 2},
        },
    )
    paper = generate_paper(db_session, exam, student_id=1)

    assert len(paper) == 4
    assert sum(1 for q in paper if q.difficulty == Difficulty.easy) == 2
    assert sum(1 for q in paper if q.difficulty == Difficulty.hard) == 2
    assert sum(1 for q in paper if q.question_type == QuestionType.mcq) == 2
    assert sum(1 for q in paper if q.question_type == QuestionType.long_answer) == 2
    # The only valid draw: easy contributes both long_answers, hard both mcqs.
    assert all(
        q.question_type == QuestionType.long_answer
        for q in paper if q.difficulty == Difficulty.easy
    )
