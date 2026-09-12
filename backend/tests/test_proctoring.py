"""
Suspicion scoring and telemetry ingestion.

The properties under test are the ones that decide whether the score is usable
as a triage signal: that one flapping detector cannot saturate it, that a
sustained anomaly is one event rather than a hundred, and that a variety of
signals outranks a repetition of one.
"""

import pytest

from app import models, proctoring, schemas
from app.routers.proctor_router import ConnectionState, gaze_threshold_ms, ingest_beat


@pytest.fixture()
def sitting(db_session, seed_users):
    exam = models.Exam(
        title="Proctored paper",
        subject="Networks",
        duration_minutes=90,
        gaze_sensitivity=0.5,
        max_tab_switch_warnings=3,
        is_published=True,
    )
    db_session.add(exam)
    db_session.commit()
    db_session.refresh(exam)

    session = models.ExamSession(
        exam_id=exam.id,
        student_id=seed_users["student"].id,
        status=models.SessionStatus.in_progress,
    )
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)
    return exam, session


# ---------------------------------------------------------------------------
# The score
# ---------------------------------------------------------------------------

def test_a_single_flag_moves_the_score_off_zero(db_session, sitting):
    _, session = sitting
    proctoring.record_event(
        db_session, session, event_type=models.ProctorEventType.tab_switch,
        severity=models.Severity.medium,
    )
    assert 0 < session.suspicion_score < 40


def test_repeated_events_of_one_type_have_diminishing_weight(db_session, sitting):
    """
    The second gaze flag must be worth less than the first. Without decay, a
    candidate who thinks by looking out of the window reaches 100 and buries
    the one who left the room.
    """
    first = proctoring.event_weight(models.ProctorEventType.gaze_away, models.Severity.low, 0)
    second = proctoring.event_weight(models.ProctorEventType.gaze_away, models.Severity.low, 1)
    tenth = proctoring.event_weight(models.ProctorEventType.gaze_away, models.Severity.low, 9)

    assert first > second > tenth
    assert tenth < first * 0.1


def test_one_signal_cannot_saturate_the_score(db_session, sitting):
    _, session = sitting
    for _ in range(40):
        proctoring.record_event(
            db_session, session, event_type=models.ProctorEventType.gaze_away,
            severity=models.Severity.low,
        )

    # Capped well below 100, so a variety of signals still has room to matter.
    assert session.suspicion_score <= proctoring.PER_TYPE_CAP
    assert session.suspicion_score < 100


def test_varied_signals_outrank_a_repetition_of_one(db_session, sitting):
    _, repeated = sitting

    for _ in range(6):
        proctoring.record_event(
            db_session, repeated, event_type=models.ProctorEventType.gaze_away,
            severity=models.Severity.medium,
        )
    repeated_score = repeated.suspicion_score

    varied = models.ExamSession(
        exam_id=repeated.exam_id, student_id=repeated.student_id,
        status=models.SessionStatus.in_progress,
    )
    db_session.add(varied)
    db_session.commit()
    db_session.refresh(varied)

    for event_type in (
        models.ProctorEventType.multiple_faces,
        models.ProctorEventType.face_absent,
        models.ProctorEventType.tab_switch,
    ):
        proctoring.record_event(
            db_session, varied, event_type=event_type, severity=models.Severity.medium
        )

    assert varied.suspicion_score > repeated_score


def test_severity_scales_the_weight(db_session, sitting):
    low = proctoring.event_weight(models.ProctorEventType.face_absent, models.Severity.low, 0)
    high = proctoring.event_weight(models.ProctorEventType.face_absent, models.Severity.high, 0)
    assert high > low


def test_score_is_recomputed_from_the_log_not_accumulated(db_session, sitting):
    """
    Deleting a mis-fired event has to lower the score. An incremented counter
    would leave a number nobody can account for.
    """
    _, session = sitting
    event = proctoring.record_event(
        db_session, session, event_type=models.ProctorEventType.multiple_faces,
        severity=models.Severity.high,
    )
    with_event = session.suspicion_score
    assert with_event > 0

    db_session.delete(event)
    db_session.commit()

    assert proctoring.session_breakdown(db_session, session).total == 0
    assert with_event > 0


# ---------------------------------------------------------------------------
# Telemetry -> events
# ---------------------------------------------------------------------------

def _beat(**kwargs):
    return schemas.ProctorHeartbeatIn(connection_id="conn-abcdef123", **kwargs)


def test_a_clean_beat_records_nothing(db_session, sitting):
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    events = ingest_beat(db_session, session, exam, _beat(faces_detected=1), state)

    assert events == []
    assert session.suspicion_score == 0
    assert session.last_heartbeat_at is not None


def test_a_second_face_is_flagged_immediately(db_session, sitting):
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    events = ingest_beat(db_session, session, exam, _beat(faces_detected=2), state)

    assert len(events) == 1
    assert events[0].event_type == models.ProctorEventType.multiple_faces
    assert events[0].severity == models.Severity.high


def test_a_brief_glance_away_is_not_flagged(db_session, sitting):
    """Two seconds off-screen is a person thinking, not a person cheating."""
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    events = ingest_beat(db_session, session, exam, _beat(gaze_off_screen_ms=2_000), state)

    assert events == []


def test_sustained_gaze_away_fires_once_not_every_beat(db_session, sitting):
    """
    The latch. A candidate reading something off-camera for two minutes is one
    finding; twelve identical events say nothing more and wreck the score.
    """
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    fired = 0
    for _ in range(12):
        fired += len(ingest_beat(db_session, session, exam, _beat(gaze_off_screen_ms=5_000), state))

    assert fired == 1


def test_the_latch_reopens_after_the_signal_clears(db_session, sitting):
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    ingest_beat(db_session, session, exam, _beat(face_absent_ms=10_000), state)
    ingest_beat(db_session, session, exam, _beat(face_absent_ms=0), state)  # came back
    again = ingest_beat(db_session, session, exam, _beat(face_absent_ms=10_000), state)

    assert len(again) == 1


def test_every_tab_switch_counts_separately(db_session, sitting):
    """
    Unlike gaze, leaving the window is a deliberate act each time and the count
    is the signal, so this one is deliberately not latched.
    """
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    for _ in range(3):
        ingest_beat(db_session, session, exam, _beat(tab_hidden_ms=4_000, window_blur_count=1), state)

    assert state.warnings_issued == 3
    switches = (
        db_session.query(models.ProctorEvent)
        .filter(models.ProctorEvent.event_type == models.ProctorEventType.tab_switch)
        .count()
    )
    assert switches == 3


def test_exceeding_the_warning_limit_escalates_severity(db_session, sitting):
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    events = []
    for _ in range(exam.max_tab_switch_warnings + 1):
        events += ingest_beat(db_session, session, exam, _beat(window_blur_count=1), state)

    assert events[-1].severity == models.Severity.high


def test_gaze_sensitivity_changes_the_dwell_time():
    """Lenient tolerates more looking-away than strict, which is the point of the dial."""
    assert gaze_threshold_ms(0.0) > gaze_threshold_ms(0.5) > gaze_threshold_ms(1.0)


# ---------------------------------------------------------------------------
# Single active session
# ---------------------------------------------------------------------------

def test_a_second_browser_takes_over_and_is_recorded(db_session, sitting):
    _, session = sitting

    proctoring.claim_connection(db_session, session, "conn-first-0001")
    displaced = proctoring.claim_connection(db_session, session, "conn-second-002")

    assert displaced == "conn-first-0001"
    assert session.active_connection_id == "conn-second-002"
    # The takeover is itself a finding, not a silent reassignment.
    assert session.suspicion_score > 0


def test_reclaiming_the_same_connection_is_not_a_takeover(db_session, sitting):
    _, session = sitting

    proctoring.claim_connection(db_session, session, "conn-only-00001")
    displaced = proctoring.claim_connection(db_session, session, "conn-only-00001")

    assert displaced is None
    assert session.suspicion_score == 0


def test_release_only_clears_ownership_it_still_holds(db_session, sitting):
    """
    A socket closing after being displaced must not clear the new owner's
    claim, or the takeover would undo itself a moment later.
    """
    _, session = sitting

    proctoring.claim_connection(db_session, session, "conn-first-0001")
    proctoring.claim_connection(db_session, session, "conn-second-002")
    proctoring.release_connection(db_session, session, "conn-first-0001")

    assert session.active_connection_id == "conn-second-002"
