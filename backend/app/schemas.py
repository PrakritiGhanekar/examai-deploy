from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field, model_validator

from .models import (
    Difficulty,
    GradingStatus,
    MultiSelectScoring,
    ProctorEventType,
    QuestionType,
    ReviewReason,
    Role,
    SessionStatus,
    Severity,
)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: Role

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------------------------------------------------------------------------
# Options (nested inside question create/update/out)
# ---------------------------------------------------------------------------

class OptionIn(BaseModel):
    text: str
    is_correct: bool = False


class OptionOut(BaseModel):
    id: int
    text: str
    is_correct: bool

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Questions
# ---------------------------------------------------------------------------

class QuestionCreate(BaseModel):
    subject: str
    topic: Optional[str] = None
    question_type: QuestionType
    difficulty: Difficulty
    prompt: str
    # Optional so that a missing value is distinguishable from a provided one;
    # image_upload questions must state their marks explicitly (see validator).
    max_marks: Optional[float] = None
    negative_marks: float = 0.0
    model_answer: Optional[str] = None
    # Enforced on save for short/long answers. Null means no limit.
    word_limit: Optional[int] = Field(default=None, gt=0)
    # The concepts the LLM grader reports against, which is what turns an
    # opaque suggested score into a breakdown an examiner can argue with.
    key_concepts: Optional[List[str]] = None
    image_url: Optional[str] = None
    options: Optional[List[OptionIn]] = None

    @model_validator(mode="after")
    def validate_text_only_fields(self):
        text_types = (QuestionType.short_answer, QuestionType.long_answer)
        if self.word_limit is not None and self.question_type not in text_types:
            raise ValueError("word_limit only applies to short_answer and long_answer questions.")
        return self

    @model_validator(mode="after")
    def validate_marks(self):
        if self.question_type == QuestionType.image_upload and self.max_marks is None:
            raise ValueError("image_upload questions must define max_marks.")
        if self.max_marks is None:
            self.max_marks = 1.0
        if self.max_marks <= 0:
            raise ValueError("max_marks must be greater than 0.")
        if self.negative_marks < 0:
            raise ValueError("negative_marks must be 0 or greater (it is a magnitude, not a signed value).")
        return self

    @model_validator(mode="after")
    def validate_options_for_type(self):
        needs_options = self.question_type in (QuestionType.mcq, QuestionType.multi_select)
        if needs_options:
            if not self.options or len(self.options) < 2:
                raise ValueError(
                    "mcq / multi_select questions need at least 2 options."
                )
            correct_count = sum(1 for o in self.options if o.is_correct)
            if self.question_type == QuestionType.mcq and correct_count != 1:
                raise ValueError("mcq questions must have exactly 1 correct option.")
            if self.question_type == QuestionType.multi_select and correct_count < 1:
                raise ValueError("multi_select questions need at least 1 correct option.")
        else:
            # short_answer / long_answer / image_upload shouldn't carry options
            self.options = None
        return self


class QuestionUpdate(BaseModel):
    subject: Optional[str] = None
    topic: Optional[str] = None
    difficulty: Optional[Difficulty] = None
    prompt: Optional[str] = None
    max_marks: Optional[float] = None
    negative_marks: Optional[float] = None
    model_answer: Optional[str] = None
    word_limit: Optional[int] = Field(default=None, gt=0)
    key_concepts: Optional[List[str]] = None
    image_url: Optional[str] = None
    options: Optional[List[OptionIn]] = None
    # question_type is intentionally not editable after creation — changing it
    # would invalidate existing answers/options. Delete and recreate instead.


class QuestionOut(BaseModel):
    id: int
    subject: str
    topic: Optional[str]
    question_type: QuestionType
    difficulty: Difficulty
    prompt: str
    max_marks: float
    negative_marks: float
    model_answer: Optional[str]
    word_limit: Optional[int] = None
    key_concepts: Optional[List[str]] = None
    image_url: Optional[str]
    created_by: Optional[int]
    created_at: datetime
    updated_at: datetime
    options: List[OptionOut] = []

    class Config:
        from_attributes = True


class PaginatedQuestions(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[QuestionOut]

# ---------------------------------------------------------------------------
# Exam configuration
# ---------------------------------------------------------------------------

def validate_exam_window(start, end, duration_minutes) -> None:
    """
    Shared by create and update: the exam window must be coherent with the
    duration, or a student could be handed a paper they cannot finish in time.
    Raises ValueError; callers surface it as a 422.
    """
    if start and end:
        if end <= start:
            raise ValueError("scheduled_end must be after scheduled_start.")
        window_minutes = (end - start).total_seconds() / 60
        if duration_minutes is not None and duration_minutes > window_minutes:
            raise ValueError(
                f"duration_minutes ({duration_minutes}) exceeds the scheduled window "
                f"({window_minutes:.0f} minutes)."
            )


# Every exam must carry at least this many questions before it can be
# published. It is a floor on all exams, distinct from the standard-paper
# shape below, which is an opt-in rule for exactly STANDARD_PAPER_SIZE
# questions in a fixed type mix. The two numbers happen to coincide today;
# they are separate constants because they answer different questions —
# "is this paper long enough to publish" and "is this the house standard
# paper" — and one may move without the other.
MINIMUM_PUBLISHED_PAPER_SIZE = 20

# The platform's standard exam shape, stated once so both the create-time and
# the publish-time checks quote the same numbers.
STANDARD_PAPER_SIZE = 20
STANDARD_TYPE_MIX: Dict[QuestionType, int] = {
    QuestionType.mcq: 12,
    QuestionType.short_answer: 5,
    QuestionType.long_answer: 3,
}


def validate_standard_paper(counts_by_type: Dict[QuestionType, int]) -> None:
    """
    Check a concrete paper against the standard shape: exactly
    STANDARD_PAPER_SIZE questions, with at least one of each type in
    STANDARD_TYPE_MIX.

    counts_by_type maps a question type to how many of it the paper holds.
    Raises ValueError naming every problem at once, so an examiner is not sent
    round the loop twice. Callers surface it as a 4xx — a paper that does not
    fit is refused outright and never truncated or padded to size.
    """
    total = sum(counts_by_type.values())
    problems = []
    if total != STANDARD_PAPER_SIZE:
        problems.append(f"it has {total} question(s), not {STANDARD_PAPER_SIZE}")

    missing = [t.value for t in STANDARD_TYPE_MIX if counts_by_type.get(t, 0) < 1]
    if missing:
        problems.append(f"it contains no questions of type: {', '.join(missing)}")

    if problems:
        expected = ", ".join(f"{count} {t.value}" for t, count in STANDARD_TYPE_MIX.items())
        raise ValueError(
            "This exam is marked as a standard paper, but "
            + "; and ".join(problems)
            + f". A standard paper is exactly {STANDARD_PAPER_SIZE} questions mixing all three "
            f"types (the reference mix is {expected}). Adjust the questions — the paper is "
            "never truncated or padded to fit."
        )


class SelectionRules(BaseModel):
    """
    How an exam picks its questions out of the bank, e.g.
        {"difficulty": {"easy": 5, "medium": 3}, "question_type": {"mcq": 8}}
    Both maps are optional, but if both are given their totals must agree —
    otherwise the rules ask for two different paper sizes at once.
    """

    difficulty: Optional[Dict[Difficulty, int]] = None
    question_type: Optional[Dict[QuestionType, int]] = None

    @model_validator(mode="after")
    def validate_counts(self):
        if not self.difficulty and not self.question_type:
            raise ValueError(
                "selection_rules must specify difficulty counts, question_type counts, or both."
            )

        for label, mapping in (("difficulty", self.difficulty), ("question_type", self.question_type)):
            for key, count in (mapping or {}).items():
                if count < 1:
                    raise ValueError(f"selection_rules.{label}.{key.value} must be at least 1.")

        if self.difficulty and self.question_type:
            by_difficulty = sum(self.difficulty.values())
            by_type = sum(self.question_type.values())
            if by_difficulty != by_type:
                raise ValueError(
                    f"selection_rules totals disagree: difficulty sums to {by_difficulty}, "
                    f"question_type sums to {by_type}."
                )
        return self

    def total_questions(self) -> int:
        if self.difficulty:
            return sum(self.difficulty.values())
        return sum((self.question_type or {}).values())


def validate_standard_selection_rules(rules: Optional["SelectionRules"]) -> None:
    """
    A standard paper drawn at random must say how many of each type it wants,
    or there is no way to know the mix will hold. Skipped entirely when the
    exam has no selection rules — a fixed paper is checked at publish instead,
    against the questions actually attached.
    """
    if rules is None:
        return
    if not rules.question_type:
        raise ValueError(
            "A standard paper needs selection_rules.question_type, naming how many of each "
            f"type to draw (the reference mix is "
            f"{', '.join(f'{c} {t.value}' for t, c in STANDARD_TYPE_MIX.items())})."
        )
    validate_standard_paper(dict(rules.question_type))


class ExamCreate(BaseModel):
    title: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    duration_minutes: int = Field(gt=0)
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None

    selection_rules: Optional[SelectionRules] = None
    randomize_questions: bool = False
    standard_paper: bool = False

    negative_marking_enabled: bool = False
    multi_select_scoring: MultiSelectScoring = MultiSelectScoring.all_or_nothing

    webcam_monitoring_enabled: bool = True
    gaze_sensitivity: float = Field(default=0.5, ge=0.0, le=1.0)
    max_tab_switch_warnings: int = Field(default=3, ge=0)
    # Suspicion at or above which a submitted paper is held back from
    # auto-publication for an examiner to read the proctoring log first.
    review_suspicion_threshold: int = Field(default=40, ge=0, le=100)

    @model_validator(mode="after")
    def validate_config(self):
        validate_exam_window(self.scheduled_start, self.scheduled_end, self.duration_minutes)
        if self.randomize_questions and self.selection_rules is None:
            raise ValueError(
                "randomize_questions requires selection_rules — there is nothing to randomize from."
            )
        if self.standard_paper:
            validate_standard_selection_rules(self.selection_rules)
        return self


class ExamUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1)
    subject: Optional[str] = Field(default=None, min_length=1)
    duration_minutes: Optional[int] = Field(default=None, gt=0)
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None

    selection_rules: Optional[SelectionRules] = None
    randomize_questions: Optional[bool] = None
    standard_paper: Optional[bool] = None

    negative_marking_enabled: Optional[bool] = None
    multi_select_scoring: Optional[MultiSelectScoring] = None

    webcam_monitoring_enabled: Optional[bool] = None
    gaze_sensitivity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    max_tab_switch_warnings: Optional[int] = Field(default=None, ge=0)
    review_suspicion_threshold: Optional[int] = Field(default=None, ge=0, le=100)
    # is_published is intentionally not editable here — use the publish endpoints,
    # which check that the exam is actually ready to be sat.


class ExamOut(BaseModel):
    id: int
    title: str
    subject: str
    duration_minutes: int
    scheduled_start: Optional[datetime]
    scheduled_end: Optional[datetime]
    selection_rules: Optional[SelectionRules]
    randomize_questions: bool
    standard_paper: bool
    negative_marking_enabled: bool
    multi_select_scoring: MultiSelectScoring
    webcam_monitoring_enabled: bool
    gaze_sensitivity: float
    max_tab_switch_warnings: int
    review_suspicion_threshold: int
    is_published: bool
    created_by: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True


class PaginatedExams(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[ExamOut]


# ---------------------------------------------------------------------------
# Exam ↔ question attachment
# ---------------------------------------------------------------------------

class ExamQuestionIn(BaseModel):
    question_id: int
    order_index: int = Field(default=0, ge=0)
    marks_override: Optional[float] = Field(default=None, gt=0)


class ExamQuestionsSet(BaseModel):
    questions: List[ExamQuestionIn]

    @model_validator(mode="after")
    def validate_no_duplicates(self):
        ids = [q.question_id for q in self.questions]
        duplicates = {i for i in ids if ids.count(i) > 1}
        if duplicates:
            raise ValueError(
                f"question_id(s) {sorted(duplicates)} appear more than once in the paper."
            )
        return self


class ExamQuestionOut(BaseModel):
    id: int
    question_id: int
    order_index: int
    marks_override: Optional[float]
    question: QuestionOut

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Exam access tokens / sessions
# ---------------------------------------------------------------------------

class ExamAccessTokenRequest(BaseModel):
    # Students omit this (or set it to their own id). Admins and examiners
    # must name the student they are admitting.
    student_id: Optional[int] = None


class ExamAccessTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    exam_id: int
    student_id: int
    session_id: int
    expires_at: datetime


class ExamSessionOut(BaseModel):
    """
    Student-facing view of their own session. suspicion_score and the proctor
    event log are deliberately absent — the spec requires students never see
    them. Examiner-facing session views are a separate schema (Weeks 5-6).
    """

    id: int
    exam_id: int
    student_id: int
    status: SessionStatus
    started_at: Optional[datetime]
    submitted_at: Optional[datetime]
    session_token_expires_at: Optional[datetime]

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Registration codes  (admin-issued invites)
# ---------------------------------------------------------------------------

class RegistrationCodeCreate(BaseModel):
    # Defaults to Student because that is what registration is for; an admin
    # can still mint an Examiner invite without a second endpoint.
    role_granted: Role = Role.student
    expires_in_days: int = Field(default=7, ge=1, le=365)


class RegistrationCodeOut(BaseModel):
    id: int
    code: str
    role_granted: Role
    created_by: Optional[int]
    created_at: datetime
    expires_at: Optional[datetime]
    used_by: Optional[int]
    used_by_name: Optional[str]
    used_at: Optional[datetime]
    is_used: bool
    is_expired: bool

    class Config:
        from_attributes = True


class PaginatedRegistrationCodes(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[RegistrationCodeOut]


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    code: str = Field(min_length=1, max_length=64)


# ---------------------------------------------------------------------------
# Sitting an exam: the student's own view of their paper
# ---------------------------------------------------------------------------

class StudentOptionOut(BaseModel):
    """An option as a candidate may see it. is_correct has no field here."""

    id: int
    text: str

    class Config:
        from_attributes = True


class StudentQuestionOut(BaseModel):
    """
    A question as a candidate may see it.

    is_correct and model_answer are absent by construction rather than stripped
    after the fact: the student-facing response is serialised through this
    schema, so there is no code path by which either can be returned. That is
    the difference between this and QuestionOut, which the examiner-only
    /paper/preview uses and which does expose both.
    """

    id: int
    subject: str
    topic: Optional[str]
    question_type: QuestionType
    difficulty: Difficulty
    prompt: str
    max_marks: float
    negative_marks: float
    image_url: Optional[str]
    options: List[StudentOptionOut] = []

    class Config:
        from_attributes = True


class AnswerIn(BaseModel):
    question_id: int
    selected_option_ids: Optional[List[int]] = None
    text_answer: Optional[str] = None
    image_answer_url: Optional[str] = None


class AnswerSave(BaseModel):
    """
    A partial save. Answers are sent as a batch and upserted, so the client can
    autosave the whole paper repeatedly without tracking what changed.
    """

    answers: List[AnswerIn]

    @model_validator(mode="after")
    def validate_no_duplicates(self):
        ids = [a.question_id for a in self.answers]
        duplicates = {i for i in ids if ids.count(i) > 1}
        if duplicates:
            raise ValueError(
                f"question_id(s) {sorted(duplicates)} appear more than once in this save."
            )
        return self


class SavedAnswerOut(BaseModel):
    question_id: int
    selected_option_ids: Optional[List[int]]
    text_answer: Optional[str]
    image_answer_url: Optional[str]

    class Config:
        from_attributes = True


class StudentPaperOut(BaseModel):
    """
    Everything the attempt screen needs in one response.

    seconds_remaining is computed on the server from started_at and the exam's
    duration, and server_time is sent alongside it so the client can run a
    countdown without its own clock ever being the authority.
    """

    exam_id: int
    session_id: int
    title: str
    subject: str
    duration_minutes: int
    status: SessionStatus
    started_at: Optional[datetime]
    server_time: datetime
    seconds_remaining: int
    questions: List[StudentQuestionOut]
    answers: List[SavedAnswerOut] = []


class AnswerSaveResult(BaseModel):
    saved: int
    seconds_remaining: int
    answers: List[SavedAnswerOut]


# ---------------------------------------------------------------------------
# Granular answer saving
# ---------------------------------------------------------------------------

class SingleAnswerSave(BaseModel):
    """
    One question's answer, saved on its own.

    The batch endpoint stays for full-paper autosave; this one exists because
    an option click should reach the server immediately and cost one small
    write, not a re-send of the whole paper.
    """

    selected_option_ids: Optional[List[int]] = None
    text_answer: Optional[str] = None


class SingleAnswerAck(BaseModel):
    """
    Acknowledgement the attempt UI renders as its save indicator.

    word_count and word_limit come back on every save so the counter under a
    textarea is driven by the server's count, not the browser's — the two
    disagree on hyphens and the server's is the one the limit is enforced on.
    """

    question_id: int
    saved_at: datetime
    seconds_remaining: int
    word_count: Optional[int] = None
    word_limit: Optional[int] = None


class ImageAnswerOut(BaseModel):
    question_id: int
    image_answer_url: str
    image_thumbnail_url: Optional[str]
    width: int
    height: int
    byte_size: int
    seconds_remaining: int


# ---------------------------------------------------------------------------
# Proctoring
# ---------------------------------------------------------------------------

class ProctorEventIn(BaseModel):
    event_type: ProctorEventType
    severity: Severity = Severity.low
    detail: Optional[str] = Field(default=None, max_length=500)
    signal_data: Optional[Dict] = None


class ProctorEventOut(BaseModel):
    id: int
    event_type: ProctorEventType
    severity: Severity
    detail: Optional[str]
    snapshot_url: Optional[str]
    suspicion_delta: int
    signal_data: Optional[Dict]
    occurred_at: datetime

    class Config:
        from_attributes = True


class ProctorHeartbeatIn(BaseModel):
    """
    One 10-second telemetry beat from the browser.

    Counters are cumulative-since-last-beat rather than absolute, so a dropped
    beat loses ten seconds of detail instead of corrupting the running totals.
    """

    connection_id: str = Field(min_length=8, max_length=64)
    faces_detected: int = Field(default=1, ge=0, le=10)
    gaze_off_screen_ms: int = Field(default=0, ge=0)
    face_absent_ms: int = Field(default=0, ge=0)
    tab_hidden_ms: int = Field(default=0, ge=0)
    window_blur_count: int = Field(default=0, ge=0)
    fullscreen_exited: bool = False
    client_timestamp: Optional[datetime] = None


class ProctorStatusOut(BaseModel):
    """What the server thinks of the sitting, echoed back on every beat."""

    session_id: int
    suspicion_score: int
    breakdown: Dict[str, float] = {}
    event_count: int
    seconds_remaining: int
    status: SessionStatus
    connection_accepted: bool = True

    # Violations counted from the persisted event log, so a reconnect cannot
    # reset them. `violations` of `max_violations` have been used; when they
    # are equal the sitting has been ended.
    violations: int = 0
    max_violations: int = 3
    terminated: bool = False

    warnings_issued: int = 0
    max_warnings: int = 3
    message: Optional[str] = None


class ProctorConsentIn(BaseModel):
    """
    Explicit agreement to webcam monitoring, recorded before the camera opens.

    Webcam frames and facial landmarks are biometric data; the sitting carries
    proof of consent and proctoring refuses to start without it.
    """

    accepted: bool


# ---------------------------------------------------------------------------
# Examiner review and grading
# ---------------------------------------------------------------------------

class ConceptBreakdownOut(BaseModel):
    matched: List[str] = []
    missed: List[str] = []


class AnswerReviewOut(BaseModel):
    """One answer as the grading drawer shows it, key and all."""

    answer_id: int
    session_id: int
    question_id: int
    student_id: int
    student_name: str
    exam_id: int
    exam_title: str

    question_type: QuestionType
    prompt: str
    model_answer: Optional[str]
    key_concepts: List[str] = []
    max_marks: float

    text_answer: Optional[str]
    word_count: Optional[int]
    image_answer_url: Optional[str]
    image_thumbnail_url: Optional[str]
    ocr_text: Optional[str]
    ocr_confidence: Optional[float]
    ocr_engine: Optional[str]

    ai_score: Optional[float]
    ai_feedback: Optional[str]
    ai_confidence: Optional[float]
    ai_model: Optional[str]
    ai_concept_breakdown: Optional[ConceptBreakdownOut]

    grading_status: GradingStatus
    review_reason: Optional[ReviewReason]
    final_score: Optional[float]
    examiner_comment: Optional[str]
    score_was_overridden: bool = False

    suspicion_score: int = 0


class PaginatedReviewQueue(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[AnswerReviewOut]


class GradeOverrideIn(BaseModel):
    """
    An examiner settling one answer.

    final_score is required even when it equals ai_score: accepting a
    suggestion is an act, and the audit trail should not have to infer it from
    the absence of a change.
    """

    final_score: float = Field(ge=0)
    examiner_comment: Optional[str] = Field(default=None, max_length=2000)


class BulkAcceptIn(BaseModel):
    """
    Accept the AI's suggestion on many answers at once.

    Capped, and confined to answers above a confidence floor, so "accept all"
    cannot be used to wave through the exact answers the model said it was
    unsure about.
    """

    answer_ids: List[int] = Field(min_length=1, max_length=200)
    min_confidence: float = Field(default=0.55, ge=0.0, le=1.0)


class BulkAcceptOut(BaseModel):
    accepted: int
    skipped_low_confidence: List[int] = []


class ResultOut(BaseModel):
    session_id: int
    student_id: int
    student_name: str
    exam_id: int
    exam_title: str
    total_score: Optional[float]
    max_possible_score: Optional[float]
    objective_score: Optional[float]
    subjective_score: Optional[float]
    negative_marks_deducted: float
    pending_review_count: int
    is_published: bool
    published_at: Optional[datetime]
    suspicion_score: int
    auto_submitted: bool
    submitted_at: Optional[datetime]


class PaginatedResults(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[ResultOut]


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------

class ExaminerOverviewOut(BaseModel):
    """The metric row at the top of the examiner dashboard."""

    active_exams: int
    live_sessions: int
    students_enrolled: int
    flagged_sessions: int
    pending_reviews: int
    awaiting_publication: int
    papers_marked_today: int
    mean_score_percent: Optional[float]


class ExamSummaryOut(BaseModel):
    """One row of the examiner's exam list."""

    exam_id: int
    title: str
    subject: str
    duration_minutes: int
    question_count: int
    is_published: bool
    scheduled_start: Optional[datetime]
    scheduled_end: Optional[datetime]
    sessions_total: int
    sessions_in_progress: int
    sessions_submitted: int
    pending_reviews: int
    flagged_sessions: int
    mean_score_percent: Optional[float]

    # Publish readiness, decided on the server so the publish screen cannot
    # disagree with what the publish endpoint will actually do. A UI that
    # re-implemented "is this long enough" would need its own copy of the
    # minimum and its own handling of randomised papers, and would drift the
    # first time either changed.
    publishable_question_count: int = 0
    minimum_questions: int = MINIMUM_PUBLISHED_PAPER_SIZE
    is_ready_to_publish: bool = False
    blocking_reason: Optional[str] = None


class StudentExamCardOut(BaseModel):
    """
    One card on the student dashboard.

    A single `state` drives the badge, so the colour and the label cannot drift
    apart the way they do when the UI recombines status flags itself.
    """

    exam_id: int
    title: str
    subject: str
    duration_minutes: int
    question_count: int
    scheduled_start: Optional[datetime]
    scheduled_end: Optional[datetime]
    state: str  # scheduled | available | in_progress | submitted | under_review | published
    session_id: Optional[int] = None
    seconds_remaining: Optional[int] = None
    submitted_at: Optional[datetime] = None
    total_score: Optional[float] = None
    max_possible_score: Optional[float] = None
    score_percent: Optional[float] = None


# ---------------------------------------------------------------------------
# A student's own feedback on a published result
# ---------------------------------------------------------------------------

class StudentAnswerFeedbackOut(BaseModel):
    """
    One marked answer as the candidate may see it.

    ai_score and ai_feedback are absent by construction, not filtered out
    afterwards. A candidate is told what they scored and what the examiner
    said; being shown the model's opinion separately would invite arguing with
    the machine rather than the person who owns the mark. The examiner's
    comment is the channel that carries reasoning back.

    correct_option_ids appears only once a result is published — by then the
    paper is over, so releasing the key costs nothing and is what makes the
    feedback useful.
    """

    question_id: int
    question_type: QuestionType
    prompt: str
    max_marks: float
    final_score: Optional[float]

    selected_option_ids: Optional[List[int]] = None
    text_answer: Optional[str] = None
    image_answer_url: Optional[str] = None

    options: List[StudentOptionOut] = []
    correct_option_ids: List[int] = []
    model_answer: Optional[str] = None
    examiner_comment: Optional[str] = None


class StudentResultFeedbackOut(BaseModel):
    exam_id: int
    exam_title: str
    subject: str
    submitted_at: Optional[datetime]
    total_score: Optional[float]
    max_possible_score: Optional[float]
    objective_score: Optional[float]
    subjective_score: Optional[float]
    negative_marks_deducted: float
    answers: List[StudentAnswerFeedbackOut] = []
