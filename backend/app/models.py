import enum
from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Enum,
    ForeignKey,
    DateTime,
    Boolean,
    Float,
    JSON,
    false,
    true,
    text,
)
from sqlalchemy.orm import relationship

from .database import Base


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Role(str, enum.Enum):
    admin = "Admin"
    examiner = "Examiner"
    student = "Student"


class QuestionType(str, enum.Enum):
    mcq = "mcq"                     # single correct option
    multi_select = "multi_select"   # multiple correct options
    short_answer = "short_answer"   # free text, brief
    long_answer = "long_answer"     # free text, essay-style
    image_upload = "image_upload"   # student uploads an image as their answer


class Difficulty(str, enum.Enum):
    easy = "easy"
    medium = "medium"
    hard = "hard"


class SessionStatus(str, enum.Enum):
    not_started = "not_started"
    in_progress = "in_progress"
    submitted = "submitted"
    terminated = "terminated"  # e.g. forced end due to proctoring violation


class ProctorEventType(str, enum.Enum):
    multiple_faces = "multiple_faces"
    face_absent = "face_absent"
    tab_switch = "tab_switch"
    gaze_away = "gaze_away"
    noise_detected = "noise_detected"
    other = "other"


class MultiSelectScoring(str, enum.Enum):
    """
    How a partially-correct multi-select answer is marked.

    all_or_nothing is the safe default: it is what candidates assume unless
    told otherwise, and partial credit on a 4-option question can otherwise be
    farmed by ticking everything.
    """

    all_or_nothing = "all_or_nothing"
    partial_credit = "partial_credit"    # (correct - incorrect) / total_correct, floored at 0


class Severity(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"


class GradingStatus(str, enum.Enum):
    """
    Where one answer has got to in the marking pipeline.

    The distinction that matters is ai_suggested vs human_reviewed: an AI
    score is never a final score. final_score stays null until an examiner
    accepts or overrides, so a result cannot be published on the model's word
    alone.
    """

    pending = "pending"                # saved, not yet marked
    auto_scored = "auto_scored"        # objective question settled by the key
    ai_suggested = "ai_suggested"      # LLM proposed a score, awaiting an examiner
    human_reviewed = "human_reviewed"  # an examiner set final_score
    skipped = "skipped"                # left blank by the candidate; scores 0


class ReviewReason(str, enum.Enum):
    """Why an answer landed in the examiner queue, so the UI can group it."""

    subjective = "subjective"          # short/long answer needing judgement
    handwritten = "handwritten"        # image upload; OCR text is advisory only
    low_confidence = "low_confidence"  # the LLM was unsure of its own score
    ocr_failed = "ocr_failed"          # text could not be extracted at all
    flagged_session = "flagged_session"  # proctoring suspicion crossed threshold


# ---------------------------------------------------------------------------
# 1. users
# ---------------------------------------------------------------------------

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(Enum(Role), nullable=False)
    is_active = Column(Boolean, default=True, server_default=true(), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    questions_created = relationship("Question", back_populates="created_by_user")
    exams_created = relationship("Exam", back_populates="created_by_user")
    exam_sessions = relationship("ExamSession", back_populates="student")
    graded_answers = relationship("Answer", back_populates="graded_by_user")


# ---------------------------------------------------------------------------
# 2. question_bank
# ---------------------------------------------------------------------------

class Question(Base):
    __tablename__ = "question_bank"

    id = Column(Integer, primary_key=True, index=True)
    subject = Column(String, index=True, nullable=False)
    topic = Column(String, index=True, nullable=True)
    question_type = Column(Enum(QuestionType), nullable=False, index=True)
    difficulty = Column(Enum(Difficulty), nullable=False, index=True)
    prompt = Column(Text, nullable=False)
    max_marks = Column(Float, default=1.0)
    negative_marks = Column(Float, default=0.0, server_default=text("0"), nullable=False)  # deducted per wrong answer; 0 = no penalty
    model_answer = Column(Text, nullable=True)  # reference answer the LLM/examiner grades subjective responses against

    # Enforced on save for short/long answers. Null means no limit. Kept on the
    # question rather than the exam because the ceiling is a property of what
    # is being asked -- a one-line definition and a three-page essay cannot
    # share a limit.
    word_limit = Column(Integer, nullable=True)

    # Concepts the model answer is built from, as a list of strings. The LLM
    # grader is asked to report which of these it found, which is what turns an
    # opaque score into a breakdown an examiner can argue with.
    key_concepts = Column(JSON, nullable=True)
    # Localised student-facing prompt/options. Keys are language codes (hi,
    # mr, kn, gu); the English source remains canonical for examiner review.
    translations = Column(JSON, nullable=True)

    image_url = Column(String, nullable=True)  # optional image attached to the prompt itself
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    created_by_user = relationship("User", back_populates="questions_created")
    options = relationship("Option", back_populates="question", cascade="all, delete-orphan")
    exam_links = relationship("ExamQuestion", back_populates="question")
    answers = relationship("Answer", back_populates="question")


# ---------------------------------------------------------------------------
# 3. options  (for mcq / multi_select questions)
# ---------------------------------------------------------------------------

class Option(Base):
    __tablename__ = "options"

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(Integer, ForeignKey("question_bank.id"), nullable=False)
    text = Column(Text, nullable=False)
    is_correct = Column(Boolean, default=False)

    question = relationship("Question", back_populates="options")


# ---------------------------------------------------------------------------
# 4. exams
# ---------------------------------------------------------------------------

class Exam(Base):
    __tablename__ = "exams"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    subject = Column(String, index=True, nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    # Papers use one of the institution's four supported grading scales.
    # Question-level marks may vary per exam through ExamQuestion.marks_override,
    # but their effective total must match this value before publication.
    total_marks = Column(Integer, default=20, server_default=text("20"), nullable=False)
    scheduled_start = Column(DateTime, nullable=True)
    scheduled_end = Column(DateTime, nullable=True)  # close of the exam window

    # Question selection rules, e.g.
    #   {"difficulty": {"easy": 5, "medium": 3, "hard": 2},
    #    "question_type": {"mcq": 6, "short_answer": 2, "long_answer": 2}}
    selection_rules = Column(JSON, nullable=True)
    randomize_questions = Column(Boolean, default=False, server_default=false(), nullable=False)  # per-student unique paper, seeded on student_id

    # The platform's total-dependent standard exam shape for one subject,
    # mixing all five supported question types. The exact count is
    # checked at publish rather than quietly truncating or padding the paper.
    standard_paper = Column(Boolean, default=False, server_default=false(), nullable=False)

    negative_marking_enabled = Column(Boolean, default=False, server_default=false(), nullable=False)
    multi_select_scoring = Column(
        Enum(MultiSelectScoring),
        default=MultiSelectScoring.all_or_nothing,
        server_default=MultiSelectScoring.all_or_nothing.value,
        nullable=False,
    )

    # Suspicion score at or above which a submitted paper is held back from
    # auto-publication for an examiner to look at the proctoring log first.
    review_suspicion_threshold = Column(Integer, default=40, server_default=text("40"), nullable=False)

    # Proctoring settings, applied per exam
    webcam_monitoring_enabled = Column(Boolean, default=True, server_default=true(), nullable=False)
    gaze_sensitivity = Column(Float, default=0.5, server_default=text("0.5"), nullable=False)  # 0.0 lenient .. 1.0 strict
    max_tab_switch_warnings = Column(Integer, default=3, server_default=text("3"), nullable=False)  # warnings before the session is auto-flagged

    is_published = Column(Boolean, default=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    created_by_user = relationship("User", back_populates="exams_created")
    exam_questions = relationship("ExamQuestion", back_populates="exam", cascade="all, delete-orphan")
    sessions = relationship("ExamSession", back_populates="exam")


# ---------------------------------------------------------------------------
# 5. exam_questions  (join table: which questions belong to which exam, in what order)
# ---------------------------------------------------------------------------

class ExamQuestion(Base):
    __tablename__ = "exam_questions"

    id = Column(Integer, primary_key=True, index=True)
    exam_id = Column(Integer, ForeignKey("exams.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("question_bank.id"), nullable=False)
    order_index = Column(Integer, default=0)
    marks_override = Column(Float, nullable=True)  # override question's default max_marks for this exam

    exam = relationship("Exam", back_populates="exam_questions")
    question = relationship("Question", back_populates="exam_links")


# ---------------------------------------------------------------------------
# 6. exam_sessions  (one student's attempt at one exam)
# ---------------------------------------------------------------------------

class ExamSession(Base):
    __tablename__ = "exam_sessions"

    id = Column(Integer, primary_key=True, index=True)
    exam_id = Column(Integer, ForeignKey("exams.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(Enum(SessionStatus), default=SessionStatus.not_started)
    started_at = Column(DateTime, nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    suspicion_score = Column(Integer, default=0, server_default=text("0"), nullable=False)  # cumulative 0-100, summed from proctor_events

    # Only a sha256 of the current exam access token is kept: a leaked database
    # then yields no usable tokens. Re-issuing overwrites it, which is what
    # makes a previously shared copy stop working.
    session_token_hash = Column(String, nullable=True)
    session_token_expires_at = Column(DateTime, nullable=True)

    # Set by the scheduler when it finalised the sitting instead of the
    # candidate doing it. Kept separate from status because "submitted" and
    # "submitted because the clock ran out" are the same state to a marker but
    # different facts to anyone auditing the sitting afterwards.
    auto_submitted = Column(Boolean, default=False, server_default=false(), nullable=False)

    # Updated by the proctoring websocket every heartbeat. Individual
    # heartbeats are deliberately not rows: at one every 10s a three-hour
    # sitting would write ~1080 of them per candidate to say nothing happened.
    # Only anomalies become proctor_events; this column carries liveness.
    last_heartbeat_at = Column(DateTime, nullable=True)

    # The connection currently allowed to stream proctoring data for this
    # sitting. A second browser opening the same exam takes ownership and the
    # displaced socket is closed, which is what makes the single-active-session
    # rule observable rather than merely asserted.
    active_connection_id = Column(String, nullable=True)

    # Recorded at admission, before the webcam is touched. Webcam frames and
    # facial landmarks are biometric data under the DPDP Act, so the sitting
    # carries proof of the candidate agreeing to be monitored, and proctoring
    # refuses to start without it.
    proctoring_consent_at = Column(DateTime, nullable=True)

    exam = relationship("Exam", back_populates="sessions")
    student = relationship("User", back_populates="exam_sessions")
    answers = relationship("Answer", back_populates="session", cascade="all, delete-orphan")
    proctor_events = relationship("ProctorEvent", back_populates="session", cascade="all, delete-orphan")
    result = relationship("Result", back_populates="session", uselist=False, cascade="all, delete-orphan")


# ---------------------------------------------------------------------------
# 7. answers  (a student's response to one question within a session)
# ---------------------------------------------------------------------------

class Answer(Base):
    __tablename__ = "answers"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("exam_sessions.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("question_bank.id"), nullable=False)

    selected_option_ids = Column(JSON, nullable=True)   # for mcq/multi_select: list[int]
    text_answer = Column(Text, nullable=True)            # for short/long answer
    answer_language = Column(String(8), nullable=True)   # language selected during the sitting
    image_answer_url = Column(String, nullable=True)     # for image_upload

    # Candidate-controlled review marker. It belongs to the sitting rather
    # than the reusable question, and must survive a refresh even when the
    # question has not been answered yet.
    is_flagged = Column(Boolean, default=False, server_default=text("false"), nullable=False)

    # Generated server-side on upload. The full image can be several megabytes
    # and the review queue shows dozens at once, so the grid loads thumbnails
    # and only the opened answer fetches the original.
    image_thumbnail_url = Column(String, nullable=True)

    # Examiner freehand strokes over a handwritten answer. Points are stored
    # normalised (0..1), so annotations stay aligned at any display size.
    image_annotations = Column(JSON, nullable=True)
    # Text notes use the same normalised coordinate system and are stored
    # separately so older freehand annotation rows remain valid.
    image_annotation_notes = Column(JSON, nullable=True)

    # Word count of text_answer at save time, stored rather than recomputed so
    # the examiner sees the count the limit was actually enforced against.
    word_count = Column(Integer, nullable=True)

    # --- OCR, for handwritten (image_upload) answers ---
    # ocr_text is advisory: it is what the pipeline read, not what the
    # candidate wrote. It is shown beside the original image and never on its
    # own, because accepting it as the answer would mark a legible page wrong
    # for the crime of bad handwriting.
    ocr_text = Column(Text, nullable=True)
    ocr_confidence = Column(Float, nullable=True)   # 0.0-1.0, mean over recognised words
    ocr_engine = Column(String, nullable=True)      # "tesseract" | "google_vision" | "stub"

    # --- Marking ---
    grading_status = Column(
        Enum(GradingStatus),
        default=GradingStatus.pending,
        server_default=GradingStatus.pending.value,
        nullable=False,
        index=True,
    )
    ai_score = Column(Float, nullable=True)
    ai_feedback = Column(Text, nullable=True)
    ai_confidence = Column(Float, nullable=True)     # 0.0-1.0 self-reported by the model
    ai_model = Column(String, nullable=True)         # which model produced ai_score
    ai_graded_at = Column(DateTime, nullable=True)

    # Itemised concept breakdown from the LLM, e.g.
    #   {"matched": ["time complexity", "base case"],
    #    "missed":  ["space complexity"]}
    # Stored structurally rather than folded into ai_feedback prose so the
    # review drawer can render it as a checklist.
    ai_concept_breakdown = Column(JSON, nullable=True)

    # Why this answer is in the examiner queue; null once it leaves.
    review_reason = Column(Enum(ReviewReason), nullable=True, index=True)

    final_score = Column(Float, nullable=True)
    examiner_comment = Column(Text, nullable=True)  # shown to the student with the mark
    graded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    graded_at = Column(DateTime, nullable=True)

    @property
    def score_was_overridden(self) -> bool:
        """True when the examiner did not simply accept the AI's number."""
        if self.ai_score is None or self.final_score is None:
            return False
        return abs(self.ai_score - self.final_score) > 1e-6

    session = relationship("ExamSession", back_populates="answers")
    question = relationship("Question", back_populates="answers")
    graded_by_user = relationship("User", back_populates="graded_answers")


# ---------------------------------------------------------------------------
# 8. results  (final aggregated result per session)
# ---------------------------------------------------------------------------

class Result(Base):
    __tablename__ = "results"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("exam_sessions.id"), unique=True, nullable=False)
    total_score = Column(Float, nullable=True)
    max_possible_score = Column(Float, nullable=True)

    # The total split by how it was arrived at. Objective marks are final the
    # moment the paper is submitted; subjective marks are not settled until an
    # examiner has been through the queue. Keeping them apart is what lets the
    # dashboard show a provisional total and say honestly how much of it is
    # still provisional.
    objective_score = Column(Float, nullable=True)
    subjective_score = Column(Float, nullable=True)
    negative_marks_deducted = Column(Float, default=0.0, server_default=text("0"), nullable=False)

    # Count of answers still awaiting an examiner. Publication is refused while
    # this is above zero.
    pending_review_count = Column(Integer, default=0, server_default=text("0"), nullable=False)

    auto_scored_at = Column(DateTime, nullable=True)  # when the objective pass ran
    is_published = Column(Boolean, default=False)
    published_at = Column(DateTime, nullable=True)

    session = relationship("ExamSession", back_populates="result")


# ---------------------------------------------------------------------------
# 9. proctor_events  (AI proctoring flags during a session)
# ---------------------------------------------------------------------------

class ProctorEvent(Base):
    __tablename__ = "proctor_events"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("exam_sessions.id"), nullable=False)
    event_type = Column(Enum(ProctorEventType), nullable=False)
    severity = Column(Enum(Severity), default=Severity.low)
    detail = Column(String, nullable=True)
    snapshot_url = Column(String, nullable=True)  # webcam still captured at the moment of the event
    suspicion_delta = Column(Integer, default=0, server_default=text("0"), nullable=False)  # points this event contributed to the session score
    signal_data = Column(JSON, nullable=True)  # structured payload: gaze vector, face count, blur duration, ...
    occurred_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("ExamSession", back_populates="proctor_events")

# ---------------------------------------------------------------------------
# 10. registration_codes  (admin-issued invites; one code creates one account)
# ---------------------------------------------------------------------------

class RegistrationCode(Base):
    """
    An admin generates a code and reads it out to the student, who redeems it
    at /auth/register.

    The code is stored in plain text, unlike exam session tokens, which are
    stored as a sha256. That is a deliberate difference: an exam token
    authenticates an in-flight sitting and is never meant to be read by a
    human, whereas this code exists precisely so an admin can re-read it off
    the dashboard and dictate it to a student. Hashing it would mean the code
    could be displayed exactly once, at creation, and an admin who lost it
    would have to issue a new one. The exposure is small and bounded: a code
    is single-use, expires, and grants only the role it names — it is an
    invite, not a credential for an existing account.
    """

    __tablename__ = "registration_codes"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True, nullable=False)
    role_granted = Column(Enum(Role), nullable=False, default=Role.student)

    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)  # null = never expires

    # used_by being non-null is what makes a code spent. The single-use rule is
    # enforced by a conditional UPDATE ... WHERE used_by IS NULL, so two
    # concurrent registrations cannot both claim it.
    used_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    used_at = Column(DateTime, nullable=True)

    # Two foreign keys into users, so each relationship has to name its own.
    created_by_user = relationship("User", foreign_keys=[created_by])
    used_by_user = relationship("User", foreign_keys=[used_by])

    # Read by RegistrationCodeOut so the admin list can show state directly.
    @property
    def is_used(self) -> bool:
        return self.used_by is not None

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= datetime.utcnow()

    @property
    def used_by_name(self):
        return self.used_by_user.name if self.used_by_user else None
