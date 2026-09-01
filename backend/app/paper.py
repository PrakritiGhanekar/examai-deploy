"""
Randomised paper generation.

Each student sitting a randomised exam gets their own question set, drawn from
the bank according to the exam's selection_rules. The draw is *deterministic*:
the same (exam, student) pair always yields the same paper, so a student who
reloads mid-exam, or whose session is recovered after a crash, sees the same
questions in the same order.
"""

import hashlib
import random
from collections import defaultdict, deque
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from . import models


class PaperGenerationError(Exception):
    """The question bank cannot satisfy this exam's selection rules."""


# ---------------------------------------------------------------------------
# Seeding
# ---------------------------------------------------------------------------

def paper_seed(exam_id: int, student_id: int) -> int:
    """
    Derive the RNG seed from the (exam, student) pair.

    Deliberately hashlib and not the built-in hash(): hash() is salted per
    process via PYTHONHASHSEED, so the "same" student would be handed a
    different paper after every server restart. sha256 is stable across
    processes, machines and Python versions.
    """
    digest = hashlib.sha256(f"exam:{exam_id}:student:{student_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


# ---------------------------------------------------------------------------
# Satisfying difficulty and question_type distributions at the same time
# ---------------------------------------------------------------------------

def _max_flow(capacity: Dict[Tuple, int], source, sink) -> Tuple[int, Dict[Tuple, int]]:
    """
    Textbook Edmonds-Karp. Iteration order is sorted so the result is
    reproducible rather than dependent on dict/set ordering.
    """
    adjacency = defaultdict(set)
    for u, v in capacity:
        adjacency[u].add(v)
        adjacency[v].add(u)

    flow: Dict[Tuple, int] = defaultdict(int)

    def find_path() -> Optional[Dict]:
        parent = {source: None}
        queue = deque([source])
        while queue:
            u = queue.popleft()
            for v in sorted(adjacency[u], key=repr):
                if v in parent:
                    continue
                if capacity.get((u, v), 0) - flow[(u, v)] > 0:
                    parent[v] = u
                    if v == sink:
                        return parent
                    queue.append(v)
        return None

    total = 0
    while True:
        parent = find_path()
        if parent is None:
            return total, flow

        path = []
        node = sink
        while parent[node] is not None:
            path.append((parent[node], node))
            node = parent[node]

        bottleneck = min(capacity.get(edge, 0) - flow[edge] for edge in path)
        for u, v in path:
            flow[(u, v)] += bottleneck
            flow[(v, u)] -= bottleneck
        total += bottleneck


def _solve_joint_distribution(
    available: Dict[Tuple[models.Difficulty, models.QuestionType], int],
    difficulty_need: Dict[models.Difficulty, int],
    type_need: Dict[models.QuestionType, int],
) -> Dict[Tuple[models.Difficulty, models.QuestionType], int]:
    """
    Decide how many questions to draw from each (difficulty, type) cell so that
    both distributions are satisfied exactly.

    This is a transportation feasibility problem, solved exactly as a max-flow:
        source -> difficulty (cap = needed)
        difficulty -> type    (cap = questions available in that cell)
        type -> sink          (cap = needed)
    A saturating flow is a valid draw; anything less means the bank cannot
    satisfy both distributions and we say so rather than quietly approximating.
    """
    capacity: Dict[Tuple, int] = {}
    for difficulty, count in difficulty_need.items():
        capacity[("src", ("d", difficulty.value))] = count
    for qtype, count in type_need.items():
        capacity[(("t", qtype.value), "sink")] = count
    for (difficulty, qtype), count in available.items():
        if difficulty in difficulty_need and qtype in type_need and count > 0:
            capacity[(("d", difficulty.value), ("t", qtype.value))] = count

    required = sum(difficulty_need.values())
    achieved, flow = _max_flow(capacity, "src", "sink")

    if achieved < required:
        raise PaperGenerationError(
            f"The question bank cannot satisfy both distributions at once: "
            f"{required} questions requested, only {achieved} can be drawn. "
            f"Loosen the difficulty or question_type counts, or add questions."
        )

    draw: Dict[Tuple[models.Difficulty, models.QuestionType], int] = {}
    for difficulty in difficulty_need:
        for qtype in type_need:
            taken = flow.get((("d", difficulty.value), ("t", qtype.value)), 0)
            if taken > 0:
                draw[(difficulty, qtype)] = taken
    return draw


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------

def _fixed_paper(db: Session, exam_id: int) -> List[models.Question]:
    rows = (
        db.query(models.ExamQuestion)
        .options(
            joinedload(models.ExamQuestion.question).joinedload(models.Question.options)
        )
        .filter(models.ExamQuestion.exam_id == exam_id)
        .order_by(models.ExamQuestion.order_index, models.ExamQuestion.id)
        .all()
    )
    return [row.question for row in rows]


def _draw(rng: random.Random, candidates: List[models.Question], count: int, label: str) -> List[models.Question]:
    if len(candidates) < count:
        raise PaperGenerationError(
            f"Not enough questions for {label}: {count} requested, {len(candidates)} available."
        )
    return rng.sample(candidates, count)


def generate_paper(db: Session, exam: models.Exam, student_id: int) -> List[models.Question]:
    """
    Return this student's paper for this exam.

    Non-randomised exams serve the attached questions in their configured
    order — every student sees the same paper. Randomised exams draw from the
    bank (scoped to the exam's subject) per selection_rules, then shuffle.
    """
    if not exam.randomize_questions:
        return _fixed_paper(db, exam.id)

    rules = exam.selection_rules or {}
    difficulty_need = {
        models.Difficulty(key): value for key, value in (rules.get("difficulty") or {}).items()
    }
    type_need = {
        models.QuestionType(key): value for key, value in (rules.get("question_type") or {}).items()
    }
    if not difficulty_need and not type_need:
        raise PaperGenerationError("Exam is randomised but its selection_rules are empty.")

    # Ordered by id so the candidate list handed to the RNG is always the same.
    pool = (
        db.query(models.Question)
        .options(joinedload(models.Question.options))
        .filter(models.Question.subject == exam.subject)
        .order_by(models.Question.id)
        .all()
    )

    rng = random.Random(paper_seed(exam.id, student_id))
    selected: List[models.Question] = []

    if difficulty_need and type_need:
        by_cell: Dict[Tuple, List[models.Question]] = defaultdict(list)
        for question in pool:
            by_cell[(question.difficulty, question.question_type)].append(question)

        available = {cell: len(items) for cell, items in by_cell.items()}
        draw = _solve_joint_distribution(available, difficulty_need, type_need)

        # Sorted so RNG consumption order — and therefore the paper — is stable.
        for difficulty, qtype in sorted(draw, key=lambda cell: (cell[0].value, cell[1].value)):
            selected += _draw(
                rng,
                by_cell[(difficulty, qtype)],
                draw[(difficulty, qtype)],
                f"{difficulty.value} / {qtype.value}",
            )

    elif difficulty_need:
        by_difficulty: Dict[models.Difficulty, List[models.Question]] = defaultdict(list)
        for question in pool:
            by_difficulty[question.difficulty].append(question)
        for difficulty in sorted(difficulty_need, key=lambda d: d.value):
            selected += _draw(
                rng,
                by_difficulty[difficulty],
                difficulty_need[difficulty],
                f"difficulty '{difficulty.value}' in {exam.subject}",
            )

    else:
        by_type: Dict[models.QuestionType, List[models.Question]] = defaultdict(list)
        for question in pool:
            by_type[question.question_type].append(question)
        for qtype in sorted(type_need, key=lambda t: t.value):
            selected += _draw(
                rng,
                by_type[qtype],
                type_need[qtype],
                f"question type '{qtype.value}' in {exam.subject}",
            )

    # Shuffle so two students drawing the same questions still see a different
    # order — the spec's "per-student unique paper".
    rng.shuffle(selected)
    return selected
