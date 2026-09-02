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


class Severity(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"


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
    scheduled_start = Column(DateTime, nullable=True)
    scheduled_end = Column(DateTime, nullable=True)  # close of the exam window

    # Question selection rules, e.g.
    #   {"difficulty": {"easy": 5, "medium": 3, "hard": 2},
    #    "question_type": {"mcq": 6, "short_answer": 2, "long_answer": 2}}
    selection_rules = Column(JSON, nullable=True)
    randomize_questions = Column(Boolean, default=False, server_default=false(), nullable=False)  # per-student unique paper, seeded on student_id

    # The platform's standard exam shape: exactly 20 questions for one subject,
    # mixing all three question types. Opt-in and off by default, so short
    # quizzes and single-topic drills are unaffected; when it is on, the
    # 20-question rule is checked explicitly at publish rather than the paper
    # being quietly truncated or padded to fit.
    standard_paper = Column(Boolean, default=False, server_default=false(), nullable=False)

    negative_marking_enabled = Column(Boolean, default=False, server_default=false(), nullable=False)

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
    image_answer_url = Column(String, nullable=True)     # for image_upload

    ai_score = Column(Float, nullable=True)
    ai_feedback = Column(Text, nullable=True)
    final_score = Column(Float, nullable=True)
    graded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    graded_at = Column(DateTime, nullable=True)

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
