MCQ_PAYLOAD = {
    "subject": "Mathematics",
    "topic": "Algebra",
    "question_type": "mcq",
    "difficulty": "easy",
    "prompt": "What is 2 + 2?",
    "max_marks": 1,
    "options": [
        {"text": "3", "is_correct": False},
        {"text": "4", "is_correct": True},
        {"text": "5", "is_correct": False},
    ],
}

MULTI_SELECT_PAYLOAD = {
    "subject": "Mathematics",
    "topic": "Number Theory",
    "question_type": "multi_select",
    "difficulty": "medium",
    "prompt": "Which of these are prime numbers?",
    "max_marks": 2,
    "options": [
        {"text": "2", "is_correct": True},
        {"text": "4", "is_correct": False},
        {"text": "7", "is_correct": True},
    ],
}

SHORT_ANSWER_PAYLOAD = {
    "subject": "Physics",
    "topic": "Mechanics",
    "question_type": "short_answer",
    "difficulty": "easy",
    "prompt": "State Newton's first law.",
    "max_marks": 2,
}

LONG_ANSWER_PAYLOAD = {
    "subject": "History",
    "topic": "Wars",
    "question_type": "long_answer",
    "difficulty": "hard",
    "prompt": "Discuss the causes of World War I.",
    "max_marks": 10,
}

IMAGE_UPLOAD_PAYLOAD = {
    "subject": "Chemistry",
    "topic": "Lab Work",
    "question_type": "image_upload",
    "difficulty": "medium",
    "prompt": "Upload a photo of your titration workings.",
    "max_marks": 5,
}


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

def test_create_mcq_question(client, admin_headers):
    res = client.post("/questions", json=MCQ_PAYLOAD, headers=admin_headers)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["question_type"] == "mcq"
    assert len(body["options"]) == 3
    assert any(o["is_correct"] for o in body["options"])


def test_create_multi_select_question(client, admin_headers):
    res = client.post("/questions", json=MULTI_SELECT_PAYLOAD, headers=admin_headers)
    assert res.status_code == 201, res.text
    body = res.json()
    correct = [o for o in body["options"] if o["is_correct"]]
    assert len(correct) == 2


def test_create_short_answer_question(client, admin_headers):
    res = client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=admin_headers)
    assert res.status_code == 201, res.text
    assert res.json()["options"] == []


def test_create_long_answer_question(client, admin_headers):
    res = client.post("/questions", json=LONG_ANSWER_PAYLOAD, headers=admin_headers)
    assert res.status_code == 201, res.text
    assert res.json()["question_type"] == "long_answer"


def test_create_image_upload_question(client, admin_headers):
    res = client.post("/questions", json=IMAGE_UPLOAD_PAYLOAD, headers=admin_headers)
    assert res.status_code == 201, res.text
    assert res.json()["question_type"] == "image_upload"


def test_examiner_can_create_question(client, examiner_headers):
    res = client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=examiner_headers)
    assert res.status_code == 201


def test_student_cannot_create_question(client, student_headers):
    res = client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=student_headers)
    assert res.status_code == 403


def test_mcq_requires_exactly_one_correct_option(client, admin_headers):
    bad_payload = dict(MCQ_PAYLOAD)
    bad_payload["options"] = [
        {"text": "3", "is_correct": True},
        {"text": "4", "is_correct": True},
    ]
    res = client.post("/questions", json=bad_payload, headers=admin_headers)
    assert res.status_code == 422


def test_mcq_requires_at_least_two_options(client, admin_headers):
    bad_payload = dict(MCQ_PAYLOAD)
    bad_payload["options"] = [{"text": "4", "is_correct": True}]
    res = client.post("/questions", json=bad_payload, headers=admin_headers)
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# Get / filter
# ---------------------------------------------------------------------------

def test_get_all_questions(client, admin_headers):
    client.post("/questions", json=MCQ_PAYLOAD, headers=admin_headers)
    res = client.get("/questions", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["total"] >= 1


def test_filter_by_subject(client, admin_headers):
    client.post("/questions", json=MCQ_PAYLOAD, headers=admin_headers)          # Mathematics
    client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=admin_headers)  # Physics

    res = client.get("/questions", params={"subject": "Physics"}, headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert all(item["subject"] == "Physics" for item in body["items"])
    assert body["total"] >= 1


def test_filter_by_difficulty(client, admin_headers):
    client.post("/questions", json=LONG_ANSWER_PAYLOAD, headers=admin_headers)  # hard

    res = client.get("/questions", params={"difficulty": "hard"}, headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert all(item["difficulty"] == "hard" for item in body["items"])


def test_filter_by_question_type(client, admin_headers):
    client.post("/questions", json=IMAGE_UPLOAD_PAYLOAD, headers=admin_headers)

    res = client.get("/questions", params={"question_type": "image_upload"}, headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert all(item["question_type"] == "image_upload" for item in body["items"])


def test_student_can_read_questions(client, student_headers, admin_headers):
    client.post("/questions", json=MCQ_PAYLOAD, headers=admin_headers)
    res = client.get("/questions", headers=student_headers)
    assert res.status_code == 200


def test_get_single_question(client, admin_headers):
    create_res = client.post("/questions", json=MCQ_PAYLOAD, headers=admin_headers)
    qid = create_res.json()["id"]

    res = client.get(f"/questions/{qid}", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["id"] == qid


def test_get_nonexistent_question_404(client, admin_headers):
    res = client.get("/questions/999999", headers=admin_headers)
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------

def test_update_question_prompt(client, admin_headers):
    create_res = client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=admin_headers)
    qid = create_res.json()["id"]

    res = client.put(f"/questions/{qid}", json={"prompt": "Updated prompt text"}, headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["prompt"] == "Updated prompt text"


def test_update_question_options(client, admin_headers):
    create_res = client.post("/questions", json=MCQ_PAYLOAD, headers=admin_headers)
    qid = create_res.json()["id"]

    new_options = [
        {"text": "10", "is_correct": False},
        {"text": "4", "is_correct": True},
    ]
    res = client.put(f"/questions/{qid}", json={"options": new_options}, headers=admin_headers)
    assert res.status_code == 200
    assert len(res.json()["options"]) == 2


def test_student_cannot_update_question(client, admin_headers, student_headers):
    create_res = client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=admin_headers)
    qid = create_res.json()["id"]

    res = client.put(f"/questions/{qid}", json={"prompt": "Hacked"}, headers=student_headers)
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

def test_delete_question(client, admin_headers):
    create_res = client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=admin_headers)
    qid = create_res.json()["id"]

    res = client.delete(f"/questions/{qid}", headers=admin_headers)
    assert res.status_code == 204

    get_res = client.get(f"/questions/{qid}", headers=admin_headers)
    assert get_res.status_code == 404


def test_student_cannot_delete_question(client, admin_headers, student_headers):
    create_res = client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=admin_headers)
    qid = create_res.json()["id"]

    res = client.delete(f"/questions/{qid}", headers=student_headers)
    assert res.status_code == 403

# ---------------------------------------------------------------------------
# Marks validation: model answer, negative marking, image_upload marks
# ---------------------------------------------------------------------------

def test_image_upload_requires_max_marks(client, admin_headers):
    bad_payload = dict(IMAGE_UPLOAD_PAYLOAD)
    del bad_payload["max_marks"]
    res = client.post("/questions", json=bad_payload, headers=admin_headers)
    assert res.status_code == 422


def test_non_image_types_default_max_marks_to_one(client, admin_headers):
    payload = dict(SHORT_ANSWER_PAYLOAD)
    del payload["max_marks"]
    res = client.post("/questions", json=payload, headers=admin_headers)
    assert res.status_code == 201, res.text
    assert res.json()["max_marks"] == 1.0


def test_max_marks_must_be_positive(client, admin_headers):
    bad_payload = dict(MCQ_PAYLOAD)
    bad_payload["max_marks"] = 0
    res = client.post("/questions", json=bad_payload, headers=admin_headers)
    assert res.status_code == 422


def test_negative_marks_default_to_zero(client, admin_headers):
    res = client.post("/questions", json=MCQ_PAYLOAD, headers=admin_headers)
    assert res.status_code == 201, res.text
    assert res.json()["negative_marks"] == 0.0


def test_negative_marks_stored_as_magnitude(client, admin_headers):
    payload = dict(MCQ_PAYLOAD)
    payload["negative_marks"] = 0.25
    res = client.post("/questions", json=payload, headers=admin_headers)
    assert res.status_code == 201, res.text
    assert res.json()["negative_marks"] == 0.25


def test_negative_marks_rejects_signed_value(client, admin_headers):
    bad_payload = dict(MCQ_PAYLOAD)
    bad_payload["negative_marks"] = -0.25
    res = client.post("/questions", json=bad_payload, headers=admin_headers)
    assert res.status_code == 422


def test_model_answer_round_trip(client, admin_headers):
    payload = dict(LONG_ANSWER_PAYLOAD)
    payload["model_answer"] = (
        "Alliance systems, militarism, imperial rivalry and the assassination "
        "at Sarajevo as the immediate trigger."
    )
    res = client.post("/questions", json=payload, headers=admin_headers)
    assert res.status_code == 201, res.text
    qid = res.json()["id"]
    assert res.json()["model_answer"] == payload["model_answer"]

    fetched = client.get(f"/questions/{qid}", headers=admin_headers)
    assert fetched.json()["model_answer"] == payload["model_answer"]


def test_model_answer_is_updatable(client, admin_headers):
    create_res = client.post("/questions", json=SHORT_ANSWER_PAYLOAD, headers=admin_headers)
    qid = create_res.json()["id"]
    assert create_res.json()["model_answer"] is None

    res = client.put(
        f"/questions/{qid}",
        json={"model_answer": "F = ma", "negative_marks": 0.5},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    assert res.json()["model_answer"] == "F = ma"
    assert res.json()["negative_marks"] == 0.5


# ---------------------------------------------------------------------------
# Fields the exam builder sets (added with the Milestone 2 marking engine)
# ---------------------------------------------------------------------------

def test_word_limit_and_key_concepts_round_trip(client, admin_headers):
    """
    These are the two fields the grading pipeline reads — the limit is enforced
    on save, and the concepts are what the LLM reports its breakdown against.
    A create path that silently dropped them would leave every question
    ungraded against a rubric nobody could see was missing.
    """
    res = client.post(
        "/questions",
        json={
            "subject": "Computer Science",
            "question_type": "short_answer",
            "difficulty": "medium",
            "prompt": "Define a binary search tree.",
            "max_marks": 4,
            "model_answer": "Left descendants smaller, right descendants larger.",
            "word_limit": 60,
            "key_concepts": ["left subtree smaller", "right subtree larger"],
        },
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["word_limit"] == 60
    assert body["key_concepts"] == ["left subtree smaller", "right subtree larger"]

    fetched = client.get(f"/questions/{body['id']}", headers=admin_headers).json()
    assert fetched["word_limit"] == 60


def test_word_limit_is_refused_on_a_question_that_takes_no_prose(client, admin_headers):
    res = client.post(
        "/questions",
        json={
            "subject": "Computer Science",
            "question_type": "mcq",
            "difficulty": "easy",
            "prompt": "Pick one.",
            "max_marks": 2,
            "word_limit": 50,
            "options": [{"text": "a", "is_correct": True}, {"text": "b", "is_correct": False}],
        },
        headers=admin_headers,
    )
    assert res.status_code == 422
    assert "word_limit only applies" in res.text


# ---------------------------------------------------------------------------
# The subject list the exam builder's dropdown is built from
# ---------------------------------------------------------------------------

def test_subjects_lists_every_subject_not_just_the_first_page(client, admin_headers):
    """
    The reason this endpoint exists. Collecting subjects from a page of
    questions silently drops any subject whose questions all fall beyond the
    page cap — with a real bank that meant an examiner could not select two of
    the four subjects at all.
    """
    # More questions in the first subject than a page holds, so a naive
    # client-side collection over page one would never reach the second.
    for i in range(101):
        res = client.post(
            "/questions",
            json={
                "subject": "Aardvark Studies",
                "question_type": "short_answer",
                "difficulty": "easy",
                "prompt": f"Filler question {i}",
                "max_marks": 1,
            },
            headers=admin_headers,
        )
        assert res.status_code == 201, res.text

    client.post(
        "/questions",
        json={
            "subject": "Zoology",
            "question_type": "short_answer",
            "difficulty": "easy",
            "prompt": "The one question in the second subject.",
            "max_marks": 1,
        },
        headers=admin_headers,
    )

    # A page cannot hold the whole bank, so anything derived from one page is
    # derived from a sample. Which subject falls off depends on the ordering,
    # so the test asserts the property rather than a particular casualty.
    page = client.get("/questions?limit=100", headers=admin_headers).json()
    assert page["total"] > len(page["items"])

    subjects = client.get("/questions/subjects", headers=admin_headers).json()
    assert "Aardvark Studies" in subjects
    assert "Zoology" in subjects


def test_subjects_are_distinct_and_sorted(client, admin_headers):
    for subject in ("Physics", "Astronomy", "Physics"):
        client.post(
            "/questions",
            json={
                "subject": subject,
                "question_type": "short_answer",
                "difficulty": "easy",
                "prompt": f"A question about {subject}.",
                "max_marks": 1,
            },
            headers=admin_headers,
        )

    subjects = client.get("/questions/subjects", headers=admin_headers).json()

    assert subjects == sorted(subjects)
    assert subjects.count("Physics") == 1


def test_subjects_route_is_not_shadowed_by_the_id_route(client, admin_headers):
    """"subjects" must not be parsed as a question id."""
    res = client.get("/questions/subjects", headers=admin_headers)
    assert res.status_code == 200
    assert isinstance(res.json(), list)
