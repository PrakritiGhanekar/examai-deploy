"""
The standard exam shape: exactly 20 questions for one subject, mixing all
three question types.

The rule is opt-in per exam via standard_paper. Exams that do not ask for it -
short quizzes, single-topic drills - keep the unconstrained behaviour, which is
why turning the rule on globally was not the design.
"""

from app.schemas import STANDARD_PAPER_SIZE, STANDARD_TYPE_MIX

SUBJECT = "Computer Science"

STANDARD_RULES = {"question_type": {t.value: c for t, c in STANDARD_TYPE_MIX.items()}}

BASE_EXAM = {
    "title": "Standard Paper",
    "subject": SUBJECT,
    "duration_minutes": 60,
}


def make_exam(client, headers, **overrides):
    payload = dict(BASE_EXAM)
    payload.update(overrides)
    return client.post("/exams", json=payload, headers=headers)


def make_question(client, headers, question_type, index):
    payload = {
        "subject": SUBJECT,
        "topic": "Seeded",
        "question_type": question_type,
        "difficulty": "easy",
        "prompt": f"{question_type} question {index}",
        "max_marks": 1,
    }
    if question_type == "mcq":
        payload["options"] = [
            {"text": "right", "is_correct": True},
            {"text": "wrong", "is_correct": False},
        ]
    else:
        payload["model_answer"] = "A reference answer."
    res = client.post("/questions", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def make_bank(client, headers, mcq=12, short_answer=5, long_answer=3):
    ids = []
    for question_type, count in (
        ("mcq", mcq),
        ("short_answer", short_answer),
        ("long_answer", long_answer),
    ):
        ids += [make_question(client, headers, question_type, i) for i in range(count)]
    return ids


def attach(client, headers, exam_id, question_ids):
    return client.put(
        f"/exams/{exam_id}/questions",
        json={"questions": [{"question_id": qid, "order_index": i}
                            for i, qid in enumerate(question_ids)]},
        headers=headers,
    )


# ---------------------------------------------------------------------------
# The rule is opt-in
# ---------------------------------------------------------------------------

def test_standard_paper_defaults_to_off(client, admin_headers):
    res = make_exam(client, admin_headers)
    assert res.status_code == 201, res.text
    assert res.json()["standard_paper"] is False


def test_a_non_standard_exam_is_still_held_to_the_platform_minimum(client, admin_headers):
    """
    Opting out of the standard shape opts out of the type mix and the
    exactly-twenty rule — not out of the floor every published exam meets.

    This test previously asserted the opposite (any number of questions was
    publishable). The platform minimum changed that: `standard_paper` is now
    about the *shape* of a paper, not about whether length is checked at all.
    """
    exam = make_exam(client, admin_headers).json()
    attach(client, admin_headers, exam["id"],
           make_bank(client, admin_headers, mcq=1, short_answer=0, long_answer=0))

    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)

    assert res.status_code == 409
    assert "minimum for a published exam is 20" in res.json()["detail"]


def test_a_non_standard_exam_of_twenty_publishes_without_the_type_mix(client, admin_headers):
    """
    The distinction that makes the two rules worth keeping apart: twenty MCQs
    and nothing else is a legitimate non-standard paper, and would be refused
    if standard_paper were set.
    """
    exam = make_exam(client, admin_headers).json()
    attach(client, admin_headers, exam["id"],
           make_bank(client, admin_headers, mcq=20, short_answer=0, long_answer=0))

    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)

    assert res.status_code == 200, res.text


# ---------------------------------------------------------------------------
# Create-time: selection rules for a randomised standard paper
# ---------------------------------------------------------------------------

def test_standard_rules_totalling_twenty_are_accepted(client, admin_headers):
    res = make_exam(
        client, admin_headers,
        standard_paper=True,
        randomize_questions=True,
        selection_rules=STANDARD_RULES,
    )
    assert res.status_code == 201, res.text
    assert res.json()["standard_paper"] is True


def test_rules_totalling_fewer_than_twenty_are_rejected(client, admin_headers):
    res = make_exam(
        client, admin_headers,
        standard_paper=True,
        randomize_questions=True,
        selection_rules={"question_type": {"mcq": 11, "short_answer": 5, "long_answer": 3}},
    )
    assert res.status_code == 422
    detail = res.text
    assert "19" in detail and str(STANDARD_PAPER_SIZE) in detail


def test_rules_totalling_more_than_twenty_are_rejected(client, admin_headers):
    res = make_exam(
        client, admin_headers,
        standard_paper=True,
        randomize_questions=True,
        selection_rules={"question_type": {"mcq": 13, "short_answer": 5, "long_answer": 3}},
    )
    assert res.status_code == 422
    assert "21" in res.text


def test_rules_missing_a_question_type_are_rejected(client, admin_headers):
    res = make_exam(
        client, admin_headers,
        standard_paper=True,
        randomize_questions=True,
        selection_rules={"question_type": {"mcq": 15, "short_answer": 5}},
    )
    assert res.status_code == 422
    assert "long_answer" in res.text


def test_difficulty_only_rules_are_rejected_for_a_standard_paper(client, admin_headers):
    """Difficulty counts alone say nothing about the type mix."""
    res = make_exam(
        client, admin_headers,
        standard_paper=True,
        randomize_questions=True,
        selection_rules={"difficulty": {"easy": 10, "medium": 10}},
    )
    assert res.status_code == 422
    assert "question_type" in res.text


def test_standard_rules_may_also_pin_difficulty_if_the_totals_agree(client, admin_headers):
    res = make_exam(
        client, admin_headers,
        standard_paper=True,
        randomize_questions=True,
        selection_rules={
            "difficulty": {"easy": 8, "medium": 8, "hard": 4},
            "question_type": STANDARD_RULES["question_type"],
        },
    )
    assert res.status_code == 201, res.text


def test_a_standard_fixed_paper_needs_no_selection_rules_at_create(client, admin_headers):
    """Its shape is checked against the attached questions, at publish."""
    res = make_exam(client, admin_headers, standard_paper=True)
    assert res.status_code == 201, res.text


# ---------------------------------------------------------------------------
# Update-time
# ---------------------------------------------------------------------------

def test_turning_on_standard_paper_rechecks_existing_rules(client, admin_headers):
    exam = make_exam(
        client, admin_headers,
        randomize_questions=True,
        selection_rules={"question_type": {"mcq": 4, "short_answer": 2}},
    ).json()

    res = client.put(f"/exams/{exam['id']}", json={"standard_paper": True}, headers=admin_headers)
    assert res.status_code == 422
    assert "6" in res.text


def test_turning_on_standard_paper_with_conforming_rules_succeeds(client, admin_headers):
    exam = make_exam(
        client, admin_headers,
        randomize_questions=True,
        selection_rules=STANDARD_RULES,
    ).json()

    res = client.put(f"/exams/{exam['id']}", json={"standard_paper": True}, headers=admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["standard_paper"] is True


def test_rules_cannot_be_edited_away_from_the_standard_shape(client, admin_headers):
    exam = make_exam(
        client, admin_headers,
        standard_paper=True,
        randomize_questions=True,
        selection_rules=STANDARD_RULES,
    ).json()

    res = client.put(
        f"/exams/{exam['id']}",
        json={"selection_rules": {"question_type": {"mcq": 10, "short_answer": 5, "long_answer": 3}}},
        headers=admin_headers,
    )
    assert res.status_code == 422
    assert "18" in res.text


# ---------------------------------------------------------------------------
# Publish-time: a fixed paper is checked against what is actually attached
# ---------------------------------------------------------------------------

def test_publishing_a_conforming_fixed_paper_succeeds(client, admin_headers):
    exam = make_exam(client, admin_headers, standard_paper=True).json()
    attach(client, admin_headers, exam["id"], make_bank(client, admin_headers))

    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["is_published"] is True


def test_publishing_nineteen_questions_is_refused(client, admin_headers):
    exam = make_exam(client, admin_headers, standard_paper=True).json()
    attach(client, admin_headers, exam["id"], make_bank(client, admin_headers, mcq=11))

    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert res.status_code == 409
    assert "19 question(s), not 20" in res.json()["detail"]


def test_publishing_twenty_one_questions_is_refused(client, admin_headers):
    exam = make_exam(client, admin_headers, standard_paper=True).json()
    attach(client, admin_headers, exam["id"], make_bank(client, admin_headers, mcq=13))

    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert res.status_code == 409
    assert "21 question(s), not 20" in res.json()["detail"]


def test_publishing_twenty_questions_of_one_type_is_refused(client, admin_headers):
    exam = make_exam(client, admin_headers, standard_paper=True).json()
    attach(client, admin_headers, exam["id"],
           make_bank(client, admin_headers, mcq=20, short_answer=0, long_answer=0))

    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert res.status_code == 409
    detail = res.json()["detail"]
    assert "short_answer" in detail and "long_answer" in detail


def test_a_refused_publish_changes_nothing(client, admin_headers):
    """Explicitly refused, never silently truncated or padded to fit."""
    exam = make_exam(client, admin_headers, standard_paper=True).json()
    attach(client, admin_headers, exam["id"], make_bank(client, admin_headers, mcq=11))

    assert client.post(f"/exams/{exam['id']}/publish", headers=admin_headers).status_code == 409

    after = client.get(f"/exams/{exam['id']}", headers=admin_headers).json()
    assert after["is_published"] is False
    attached = client.get(f"/exams/{exam['id']}/questions", headers=admin_headers).json()
    assert len(attached) == 19


def test_publishing_a_randomised_standard_paper_succeeds(client, admin_headers):
    make_bank(client, admin_headers)
    exam = make_exam(
        client, admin_headers,
        standard_paper=True,
        randomize_questions=True,
        selection_rules=STANDARD_RULES,
    ).json()

    res = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers)
    assert res.status_code == 200, res.text


def test_the_error_names_both_problems_at_once(client, admin_headers):
    exam = make_exam(client, admin_headers, standard_paper=True).json()
    attach(client, admin_headers, exam["id"],
           make_bank(client, admin_headers, mcq=5, short_answer=0, long_answer=0))

    detail = client.post(f"/exams/{exam['id']}/publish", headers=admin_headers).json()["detail"]
    assert "5 question(s), not 20" in detail
    assert "short_answer" in detail and "long_answer" in detail
