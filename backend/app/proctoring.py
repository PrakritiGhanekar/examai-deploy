"""
Telemetry ingestion and the composite suspicion score.

The score is an *index for an examiner's attention*, not a verdict. Nothing in
this module fails a candidate or ends a sitting on its own: a high score sorts
a paper to the top of the review queue and holds it back from auto-publication
so a person looks at the log. That framing decides the maths below, in
particular the diminishing returns.

Why events decay in weight rather than summing linearly: a candidate sitting
near a window, or one whose younger sibling walks through the room four times,
generates genuinely repeated flags without cheating. Linear accumulation would
put them past 100 inside twenty minutes and bury the one candidate whose face
left frame for six straight minutes. Repeated instances of the same signal are
therefore worth progressively less, while a *variety* of signals is worth more
— two different kinds of anomaly are far more interesting than ten of one.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from . import models
from .auth import utcnow

logger = logging.getLogger(__name__)

# Base points for the first occurrence of each signal, before severity.
# Ordered by how hard the behaviour is to explain innocently.
BASE_WEIGHTS: Dict[models.ProctorEventType, float] = {
    models.ProctorEventType.multiple_faces: 18.0,  # someone else is in shot
    models.ProctorEventType.face_absent: 12.0,     # candidate left the camera
    models.ProctorEventType.tab_switch: 10.0,      # deliberate, and logged precisely
    models.ProctorEventType.gaze_away: 4.0,        # weakest signal; people think by looking away
    models.ProctorEventType.noise_detected: 3.0,
    models.ProctorEventType.other: 2.0,
}

SEVERITY_MULTIPLIER: Dict[models.Severity, float] = {
    models.Severity.low: 0.5,
    models.Severity.medium: 1.0,
    models.Severity.high: 1.6,
}

# Each further event of the same type is worth this much of the previous one.
REPEAT_DECAY = 0.6

# No single signal may exceed this share of the scale, so one flapping detector
# cannot drive a session to 100 by itself.
PER_TYPE_CAP = 35.0

MAX_SUSPICION = 100

# Signals that count towards ending a sitting.
#
# Deliberately narrow: these are the two an invigilator in a room would act on
# — someone else in shot, and leaving the exam window — and both are
# unambiguous. Gaze drift is excluded on purpose. It is the weakest signal in
# the set, people look away to think, and a detector running on a laptop
# webcam under a desk lamp is not accurate enough to end someone's exam on.
VIOLATION_TYPES = (
    models.ProctorEventType.multiple_faces,
    models.ProctorEventType.tab_switch,
)


def violation_count(db: Session, session: models.ExamSession) -> int:
    """
    How many ending-relevant violations this sitting has recorded.

    Counted from the persisted events rather than from a per-connection
    counter, so closing the tab and reconnecting does not reset the tally —
    which would otherwise be the obvious way to get unlimited warnings.
    """
    return (
        db.query(models.ProctorEvent)
        .filter(
            models.ProctorEvent.session_id == session.id,
            models.ProctorEvent.event_type.in_(VIOLATION_TYPES),
        )
        .count()
    )


# A sitting with no heartbeat for this long is treated as disconnected. Three
# missed 10s beats, which tolerates a brief wifi drop without crying foul.
HEARTBEAT_TIMEOUT = timedelta(seconds=35)


@dataclass
class SuspicionBreakdown:
    """Per-signal contribution, so the UI can explain the number it shows."""

    total: int
    by_type: Dict[str, float]
    event_count: int

    def as_dict(self) -> dict:
        return {
            "total": self.total,
            "by_type": {k: round(v, 1) for k, v in self.by_type.items()},
            "event_count": self.event_count,
        }


def event_weight(
    event_type: models.ProctorEventType,
    severity: models.Severity,
    prior_count: int,
) -> float:
    """Points one event contributes given how many of its type came before it."""
    base = BASE_WEIGHTS.get(event_type, BASE_WEIGHTS[models.ProctorEventType.other])
    multiplier = SEVERITY_MULTIPLIER.get(severity, 1.0)
    return round(base * multiplier * (REPEAT_DECAY ** prior_count), 2)


def compute_suspicion(events: List[models.ProctorEvent]) -> SuspicionBreakdown:
    """
    Fold a session's whole event log into a 0-100 score.

    Recomputed from the log rather than incremented in place, so deleting a
    mis-fired event actually lowers the score instead of leaving a number
    nobody can account for.
    """
    seen: Dict[models.ProctorEventType, int] = {}
    by_type: Dict[str, float] = {}

    for event in sorted(events, key=lambda e: (e.occurred_at or utcnow(), e.id or 0)):
        prior = seen.get(event.event_type, 0)
        weight = event_weight(event.event_type, event.severity or models.Severity.low, prior)
        seen[event.event_type] = prior + 1

        key = event.event_type.value
        by_type[key] = min(PER_TYPE_CAP, by_type.get(key, 0.0) + weight)

    total = min(MAX_SUSPICION, int(round(sum(by_type.values()))))
    return SuspicionBreakdown(total=total, by_type=by_type, event_count=len(events))


def record_event(
    db: Session,
    session: models.ExamSession,
    *,
    event_type: models.ProctorEventType,
    severity: models.Severity = models.Severity.low,
    detail: Optional[str] = None,
    signal_data: Optional[dict] = None,
    snapshot_url: Optional[str] = None,
    commit: bool = True,
) -> models.ProctorEvent:
    """
    Persist one anomaly and refresh the session's suspicion score.

    suspicion_delta is stored on the event so the review UI can show what each
    flag actually cost without re-deriving the decay curve in the browser.
    """
    prior = (
        db.query(models.ProctorEvent)
        .filter(
            models.ProctorEvent.session_id == session.id,
            models.ProctorEvent.event_type == event_type,
        )
        .count()
    )

    event = models.ProctorEvent(
        session_id=session.id,
        event_type=event_type,
        severity=severity,
        detail=detail,
        signal_data=signal_data,
        snapshot_url=snapshot_url,
        suspicion_delta=int(round(event_weight(event_type, severity, prior))),
        occurred_at=utcnow(),
    )
    db.add(event)
    db.flush()  # the event must be in the query below

    events = (
        db.query(models.ProctorEvent)
        .filter(models.ProctorEvent.session_id == session.id)
        .all()
    )
    session.suspicion_score = compute_suspicion(events).total

    if commit:
        db.commit()
        db.refresh(event)
    return event


def session_breakdown(db: Session, session: models.ExamSession) -> SuspicionBreakdown:
    events = (
        db.query(models.ProctorEvent)
        .filter(models.ProctorEvent.session_id == session.id)
        .all()
    )
    return compute_suspicion(events)


# ---------------------------------------------------------------------------
# Single active session
# ---------------------------------------------------------------------------

def claim_connection(db: Session, session: models.ExamSession, connection_id: str) -> Optional[str]:
    """
    Make `connection_id` the one socket allowed to stream for this sitting.

    Returns the id of the connection it displaced, if any, so the caller can
    close that socket. Last-writer-wins rather than first-writer-wins on
    purpose: a candidate whose browser crashed must be able to rejoin, and the
    displaced socket is recorded as an event either way, so a genuine second
    device shows up in the log rather than being silently refused.
    """
    previous = session.active_connection_id
    session.active_connection_id = connection_id
    session.last_heartbeat_at = utcnow()

    if previous and previous != connection_id:
        record_event(
            db,
            session,
            event_type=models.ProctorEventType.other,
            severity=models.Severity.medium,
            detail="A second browser session took over this sitting.",
            signal_data={"displaced_connection": previous, "new_connection": connection_id},
            commit=False,
        )

    db.commit()
    return previous if previous != connection_id else None


def release_connection(db: Session, session: models.ExamSession, connection_id: str) -> None:
    """Clear ownership, but only if this connection still holds it."""
    if session.active_connection_id == connection_id:
        session.active_connection_id = None
        db.commit()


def heartbeat(db: Session, session: models.ExamSession) -> None:
    session.last_heartbeat_at = utcnow()
    db.commit()


def is_stale(session: models.ExamSession) -> bool:
    """True when the sitting has gone quiet for longer than the tolerance."""
    if session.last_heartbeat_at is None:
        return False
    return utcnow() - session.last_heartbeat_at > HEARTBEAT_TIMEOUT
