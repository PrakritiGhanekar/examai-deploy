"""
Proctoring telemetry ingestion.

The browser does the vision work — MediaPipe face detection and FaceMesh run on
the candidate's own machine — and sends *summaries* here every ten seconds:
how long a face was absent, how long gaze sat off-screen, how many faces were
in frame, how long the tab was hidden. Video never leaves the device. That is
both a privacy position and an engineering one: streaming webcam to the server
for a room full of candidates costs bandwidth nobody has, and the detection
runs better at 30fps locally than at whatever survives an upload.

The server's job is to decide which summaries are anomalies worth recording,
because the client cannot be trusted to decide that — it is running on the
machine of the person being invigilated. Thresholds, weights and the resulting
suspicion score all live server-side.

A websocket carries the beats. Two things make that worth the complexity over
polling: the server can push back — a warning, a lockout, the news that
another browser has taken the sitting over — and the socket closing is itself
a signal that the candidate's client went away.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from jose import JWTError, jwt
from pydantic import ValidationError
from sqlalchemy.orm import Session

from .. import models, proctoring, schemas
from ..auth import (
    ALGORITHM,
    SECRET_KEY,
    TOKEN_TYPE_EXAM,
    get_exam_session,
    hash_token,
    require_role,
    utcnow,
)
from ..database import SessionLocal, get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/exams", tags=["proctoring"])

# How long a signal must persist within the rolling window before it becomes an
# event. These are what stop a candidate who glances at their keyboard from
# being flagged, while still catching one who is reading something off-camera.
FACE_ABSENT_TRIGGER_MS = 8_000
GAZE_AWAY_BASE_MS = 6_000
TAB_HIDDEN_TRIGGER_MS = 1_000  # any deliberate switch away counts

# Once a signal fires, it is not allowed to fire again until it has cleared,
# so one continuous two-minute absence is one event rather than twelve.
_CLEARED = 0


def gaze_threshold_ms(sensitivity: Optional[float]) -> int:
    """
    Map the exam's 0.0-1.0 gaze sensitivity onto a dwell time.

    Lenient doubles the tolerance, strict halves it. An examiner setting this
    is really choosing how much looking-away is normal for their subject — a
    maths paper with rough working on paper is not a comprehension test.
    """
    value = 0.5 if sensitivity is None else max(0.0, min(1.0, float(sensitivity)))
    return int(GAZE_AWAY_BASE_MS * (2.0 - 1.5 * value))


@dataclass
class ConnectionState:
    """
    Running totals for one open socket.

    Held in memory rather than in the database on purpose. These are the
    accumulators behind "has this been going on long enough to matter", they
    change every ten seconds, and losing them on a reconnect is the correct
    behaviour anyway — a fresh connection starts a fresh window. Only the
    anomalies they produce are persisted.
    """

    session_id: int
    connection_id: str
    face_absent_ms: int = 0
    gaze_away_ms: int = 0
    tab_hidden_ms: int = 0
    warnings_issued: int = 0
    beats: int = 0
    fired: Dict[str, bool] = field(default_factory=dict)


class ProctorConnectionManager:
    """
    Tracks the live socket per sitting so a displaced one can be closed.

    Single-process only. Behind more than one worker this needs to move to
    Redis pub/sub; the single-active-session rule itself survives either way
    because ownership is recorded on the session row, and a displaced worker
    simply finds out on its next beat rather than being told immediately.
    """

    def __init__(self) -> None:
        self._sockets: Dict[int, WebSocket] = {}
        self._state: Dict[str, ConnectionState] = {}

    def register(self, session_id: int, connection_id: str, socket: WebSocket) -> Optional[WebSocket]:
        displaced = self._sockets.get(session_id)
        self._sockets[session_id] = socket
        self._state[connection_id] = ConnectionState(session_id=session_id, connection_id=connection_id)
        return displaced if displaced is not socket else None

    def state(self, connection_id: str) -> Optional[ConnectionState]:
        return self._state.get(connection_id)

    def drop(self, session_id: int, connection_id: str) -> None:
        if self._sockets.get(session_id) is not None and connection_id in self._state:
            if self._state[connection_id].session_id == session_id:
                self._sockets.pop(session_id, None)
        self._state.pop(connection_id, None)


manager = ProctorConnectionManager()


# ---------------------------------------------------------------------------
# Websocket authentication
# ---------------------------------------------------------------------------

def _session_from_exam_token(db: Session, token: str, exam_id: int) -> models.ExamSession:
    """
    Validate an exam token outside the HTTP dependency system.

    get_exam_session cannot be used here: it depends on OAuth2PasswordBearer,
    which reads an Authorization header, and the browser WebSocket API cannot
    set one. The token arrives in the first frame instead — deliberately not in
    the query string, which ends up in proxy and server access logs in a way
    headers do not.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise PermissionError("Invalid exam token.")

    if payload.get("typ") != TOKEN_TYPE_EXAM:
        raise PermissionError("A login token cannot open a proctoring socket.")
    if int(payload.get("exam_id", -1)) != int(exam_id):
        raise PermissionError("This token was not issued for this exam.")

    session = (
        db.query(models.ExamSession)
        .filter(
            models.ExamSession.exam_id == int(exam_id),
            models.ExamSession.student_id == int(payload.get("sub", -1)),
        )
        .first()
    )
    if session is None or session.session_token_hash != hash_token(token):
        raise PermissionError("Exam session token is invalid or has been superseded.")
    if session.session_token_expires_at is None or session.session_token_expires_at <= utcnow():
        raise PermissionError("Exam session token has expired.")
    if session.status in (models.SessionStatus.submitted, models.SessionStatus.terminated):
        raise PermissionError(f"This sitting is already {session.status.value}.")
    if session.proctoring_consent_at is None:
        raise PermissionError("Proctoring consent has not been recorded for this sitting.")
    return session


# ---------------------------------------------------------------------------
# Telemetry -> events
# ---------------------------------------------------------------------------

def ingest_beat(
    db: Session,
    session: models.ExamSession,
    exam: models.Exam,
    beat: schemas.ProctorHeartbeatIn,
    state: ConnectionState,
) -> list:
    """
    Turn one heartbeat into zero or more persisted anomalies.

    Each signal has to persist past its threshold before it fires, and cannot
    fire again until a beat reports it clear. Without the latch, a candidate
    who genuinely stepped away would accumulate an event every ten seconds for
    as long as they were gone, which says nothing more than the first one did
    and wrecks the score.
    """
    events = []
    state.beats += 1

    # --- more than one person in frame ---------------------------------
    if beat.faces_detected > 1:
        if not state.fired.get("multiple_faces"):
            events.append(
                proctoring.record_event(
                    db,
                    session,
                    event_type=models.ProctorEventType.multiple_faces,
                    severity=models.Severity.high,
                    detail=f"{beat.faces_detected} faces detected in frame.",
                    signal_data={"faces": beat.faces_detected, "beat": state.beats},
                )
            )
            state.fired["multiple_faces"] = True
    else:
        state.fired["multiple_faces"] = False

    # --- candidate not in frame ----------------------------------------
    if beat.face_absent_ms > 0:
        state.face_absent_ms += beat.face_absent_ms
        if state.face_absent_ms >= FACE_ABSENT_TRIGGER_MS and not state.fired.get("face_absent"):
            events.append(
                proctoring.record_event(
                    db,
                    session,
                    event_type=models.ProctorEventType.face_absent,
                    severity=models.Severity.medium,
                    detail=f"No face detected for {state.face_absent_ms / 1000:.0f}s.",
                    signal_data={"absent_ms": state.face_absent_ms},
                )
            )
            state.fired["face_absent"] = True
    else:
        state.face_absent_ms = _CLEARED
        state.fired["face_absent"] = False

    # --- sustained off-screen gaze -------------------------------------
    threshold = gaze_threshold_ms(exam.gaze_sensitivity)
    if beat.gaze_off_screen_ms > 0:
        state.gaze_away_ms += beat.gaze_off_screen_ms
        if state.gaze_away_ms >= threshold and not state.fired.get("gaze_away"):
            events.append(
                proctoring.record_event(
                    db,
                    session,
                    event_type=models.ProctorEventType.gaze_away,
                    severity=models.Severity.low,
                    detail=f"Gaze off-screen for {state.gaze_away_ms / 1000:.0f}s.",
                    signal_data={
                        "gaze_ms": state.gaze_away_ms,
                        "threshold_ms": threshold,
                        "sensitivity": exam.gaze_sensitivity,
                    },
                )
            )
            state.fired["gaze_away"] = True
    else:
        state.gaze_away_ms = _CLEARED
        state.fired["gaze_away"] = False

    # --- left the exam tab or window -----------------------------------
    # Not latched: every switch away is its own deliberate act, unlike gaze,
    # and the count is the whole point of the signal.
    if beat.tab_hidden_ms >= TAB_HIDDEN_TRIGGER_MS or beat.window_blur_count > 0:
        state.warnings_issued += 1
        severity = (
            models.Severity.high
            if state.warnings_issued > (exam.max_tab_switch_warnings or 3)
            else models.Severity.medium
        )
        events.append(
            proctoring.record_event(
                db,
                session,
                event_type=models.ProctorEventType.tab_switch,
                severity=severity,
                detail=(
                    f"Left the exam window {beat.window_blur_count} time(s); "
                    f"hidden for {beat.tab_hidden_ms / 1000:.0f}s."
                ),
                signal_data={
                    "hidden_ms": beat.tab_hidden_ms,
                    "blur_count": beat.window_blur_count,
                    "warning_number": state.warnings_issued,
                },
            )
        )

    if beat.fullscreen_exited:
        events.append(
            proctoring.record_event(
                db,
                session,
                event_type=models.ProctorEventType.other,
                severity=models.Severity.medium,
                detail="Exited fullscreen during the exam.",
                signal_data={"fullscreen_exited": True},
            )
        )

    proctoring.heartbeat(db, session)
    return events


def violation_limit(exam: models.Exam) -> int:
    """
    How many violations a sitting gets before it is ended.

    Reuses the exam's max_tab_switch_warnings so the limit stays configurable
    per exam. With the default of 3 a candidate is warned twice and the third
    violation ends the paper.
    """
    return max(1, exam.max_tab_switch_warnings or 3)


def enforce_violation_limit(
    db: Session, session: models.ExamSession, exam: models.Exam
) -> bool:
    """
    End the sitting if it has used up its violations. Returns whether it did.

    The paper is still marked. A detector deciding someone gets no mark at all
    is a punishment no person reviewed; ending the sitting and flagging it for
    an examiner is the part a machine can justify.
    """
    if session.status in (models.SessionStatus.submitted, models.SessionStatus.terminated):
        return False
    if proctoring.violation_count(db, session) < violation_limit(exam):
        return False

    from ..submission import finalise_session

    logger.info("Session %s hit the violation limit; ending the sitting.", session.id)
    finalise_session(db, session, auto=True, terminate=True)
    return True


def _status_payload(
    db: Session,
    session: models.ExamSession,
    exam: models.Exam,
    state: ConnectionState,
    message: Optional[str] = None,
) -> dict:
    from ..scheduler import deadline_for

    deadline = deadline_for(exam, session)
    remaining = (
        exam.duration_minutes * 60
        if deadline is None
        else max(0, int((deadline - utcnow()).total_seconds()))
    )
    breakdown = proctoring.session_breakdown(db, session)
    used = proctoring.violation_count(db, session)
    limit = violation_limit(exam)

    return schemas.ProctorStatusOut(
        session_id=session.id,
        suspicion_score=breakdown.total,
        breakdown={k: round(v, 1) for k, v in breakdown.by_type.items()},
        event_count=breakdown.event_count,
        seconds_remaining=remaining,
        status=session.status,
        violations=used,
        max_violations=limit,
        terminated=session.status == models.SessionStatus.terminated,
        warnings_issued=used,
        max_warnings=limit,
        message=message,
    ).model_dump(mode="json")


# ---------------------------------------------------------------------------
# The socket
# ---------------------------------------------------------------------------

@router.websocket("/{exam_id}/proctor/ws")
async def proctor_socket(websocket: WebSocket, exam_id: int):
    """
    Protocol, all JSON frames:

        client -> {"type": "auth", "token": "<exam token>", "connection_id": "<uuid>"}
        server -> {"type": "ready", ...status...}
        client -> {"type": "beat", ...ProctorHeartbeatIn...}     every 10s
        server -> {"type": "status", ...status...}
        server -> {"type": "displaced"} then close, if another browser takes over

    The socket owns its own database session for its whole lifetime rather than
    using get_db: a request-scoped session would be closed the moment the
    handshake returned, and this connection outlives that by the length of the
    exam.
    """
    await websocket.accept()
    db = SessionLocal()
    session: Optional[models.ExamSession] = None
    connection_id = ""

    try:
        handshake = await websocket.receive_json()
        if handshake.get("type") != "auth":
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Expected auth frame.")
            return

        connection_id = str(handshake.get("connection_id") or "")
        if len(connection_id) < 8:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="connection_id required.")
            return

        try:
            session = _session_from_exam_token(db, str(handshake.get("token") or ""), exam_id)
        except PermissionError as exc:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason=str(exc))
            return

        exam = session.exam

        # Take ownership. Anything already streaming for this sitting is told
        # why it is being closed rather than simply dropped.
        displaced_socket = manager.register(session.id, connection_id, websocket)
        proctoring.claim_connection(db, session, connection_id)
        if displaced_socket is not None:
            try:
                await displaced_socket.send_json(
                    {"type": "displaced", "message": "This exam was opened in another window."}
                )
                await displaced_socket.close(code=status.WS_1008_POLICY_VIOLATION)
            except Exception:  # noqa: BLE001 - the old socket may already be gone
                pass

        state = manager.state(connection_id)
        await websocket.send_json({"type": "ready", **_status_payload(db, session, exam, state)})

        while True:
            frame = await websocket.receive_json()
            frame_type = frame.get("type")

            if frame_type == "bye":
                break

            if frame_type != "beat":
                await websocket.send_json({"type": "error", "message": f"Unknown frame type {frame_type!r}."})
                continue

            # A beat from a connection that has since been displaced is
            # refused; otherwise two browsers would both be writing events.
            db.refresh(session)
            if session.active_connection_id != connection_id:
                await websocket.send_json(
                    {"type": "displaced", "message": "This exam was opened in another window."}
                )
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

            try:
                beat = schemas.ProctorHeartbeatIn(**{k: v for k, v in frame.items() if k != "type"})
            except ValidationError as exc:
                await websocket.send_json({"type": "error", "message": exc.errors()[0]["msg"]})
                continue

            events = ingest_beat(db, session, exam, beat, state)

            if enforce_violation_limit(db, session, exam):
                await websocket.send_json(
                    {
                        "type": "terminated",
                        "message": (
                            "Your exam has been submitted automatically after "
                            f"{violation_limit(exam)} proctoring violations. "
                            "Your answers have been saved and will be marked."
                        ),
                        **_status_payload(db, session, exam, state),
                    }
                )
                await websocket.close(code=status.WS_1000_NORMAL_CLOSURE)
                return

            warning = None
            if events:
                used = proctoring.violation_count(db, session)
                limit = violation_limit(exam)
                remaining_violations = limit - used
                if remaining_violations == 1:
                    # The last warning has to say what happens next, or it is
                    # just another notice the candidate learns to dismiss.
                    warning = (
                        f"{events[-1].detail} This is your final warning — "
                        "the next violation will submit your exam automatically."
                    )
                elif remaining_violations > 1:
                    warning = (
                        f"{events[-1].detail} Warning {used} of {limit - 1}."
                    )
                else:
                    warning = events[-1].detail

            await websocket.send_json(
                {"type": "status", **_status_payload(db, session, exam, state, warning)}
            )

    except WebSocketDisconnect:
        logger.info("Proctor socket disconnected for session %s", session.id if session else "?")
    except Exception:  # noqa: BLE001 - never let a socket handler take the worker down
        logger.exception("Proctor socket error")
    finally:
        if session is not None and connection_id:
            manager.drop(session.id, connection_id)
            try:
                proctoring.release_connection(db, session, connection_id)
            except Exception:  # noqa: BLE001
                db.rollback()
        db.close()


# ---------------------------------------------------------------------------
# REST fallback and examiner reads
# ---------------------------------------------------------------------------

@router.post(
    "/{exam_id}/proctor/events",
    response_model=schemas.ProctorStatusOut,
    status_code=status.HTTP_201_CREATED,
)
def post_proctor_event(
    exam_id: int,
    payload: schemas.ProctorEventIn,
    db: Session = Depends(get_db),
    session: models.ExamSession = Depends(get_exam_session),
):
    """
    Record one anomaly over plain HTTP.

    Kept alongside the socket because websockets are the first thing a
    corporate proxy or a flaky campus network breaks, and a sitting where
    proctoring silently stopped working is worse than one with no proctoring
    at all — it looks clean.
    """
    exam = db.query(models.Exam).filter(models.Exam.id == exam_id).first()
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found.")

    proctoring.record_event(
        db,
        session,
        event_type=payload.event_type,
        severity=payload.severity,
        detail=payload.detail,
        signal_data=payload.signal_data,
    )

    # The same limit applies here. Without it, a client that could not open a
    # websocket would get unlimited violations, which makes the fallback the
    # path worth choosing.
    enforce_violation_limit(db, session, exam)

    breakdown = proctoring.session_breakdown(db, session)

    from ..scheduler import deadline_for

    deadline = deadline_for(exam, session)
    remaining = (
        exam.duration_minutes * 60
        if deadline is None
        else max(0, int((deadline - utcnow()).total_seconds()))
    )

    used = proctoring.violation_count(db, session)
    limit = violation_limit(exam)

    return schemas.ProctorStatusOut(
        session_id=session.id,
        suspicion_score=breakdown.total,
        breakdown={k: round(v, 1) for k, v in breakdown.by_type.items()},
        event_count=breakdown.event_count,
        seconds_remaining=remaining,
        status=session.status,
        violations=used,
        max_violations=limit,
        terminated=session.status == models.SessionStatus.terminated,
        warnings_issued=used,
        max_warnings=limit,
    )


@router.get(
    "/{exam_id}/sessions/{session_id}/proctor-events",
    response_model=list[schemas.ProctorEventOut],
    dependencies=[Depends(require_role("Admin", "Examiner"))],
)
def list_proctor_events(
    exam_id: int,
    session_id: int,
    db: Session = Depends(get_db),
):
    """The invigilation log for one sitting, newest last, for the review panel."""
    session = (
        db.query(models.ExamSession)
        .filter(
            models.ExamSession.id == session_id,
            models.ExamSession.exam_id == exam_id,
        )
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found for this exam.")

    return (
        db.query(models.ProctorEvent)
        .filter(models.ProctorEvent.session_id == session_id)
        .order_by(models.ProctorEvent.occurred_at.asc())
        .all()
    )
