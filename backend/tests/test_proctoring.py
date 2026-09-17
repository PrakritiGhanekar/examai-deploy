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


# ---------------------------------------------------------------------------
# Violations that end a sitting
# ---------------------------------------------------------------------------

from app.routers.proctor_router import enforce_violation_limit, violation_limit


def _tab_switch(db, session, exam, state):
    return ingest_beat(db, session, exam, _beat(tab_hidden_ms=4_000, window_blur_count=1), state)


def test_two_violations_warn_and_do_not_end_the_sitting(db_session, sitting):
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    _tab_switch(db_session, session, exam, state)
    ended_after_one = enforce_violation_limit(db_session, session, exam)
    _tab_switch(db_session, session, exam, state)
    ended_after_two = enforce_violation_limit(db_session, session, exam)

    assert ended_after_one is False
    assert ended_after_two is False
    assert session.status == models.SessionStatus.in_progress
    assert proctoring.violation_count(db_session, session) == 2


def test_the_third_violation_ends_the_sitting(db_session, sitting):
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    for _ in range(3):
        _tab_switch(db_session, session, exam, state)
    ended = enforce_violation_limit(db_session, session, exam)

    assert ended is True
    # terminated, not submitted: an examiner reading the result needs to know
    # the paper was force-ended rather than handed in.
    assert session.status == models.SessionStatus.terminated
    assert session.auto_submitted is True


def test_an_ended_sitting_is_still_marked(db_session, sitting):
    """
    The candidate's answers are still their answers. Withholding the mark
    would be a second punishment decided by a detector rather than a person.
    """
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    for _ in range(3):
        _tab_switch(db_session, session, exam, state)
    enforce_violation_limit(db_session, session, exam)

    assert session.result is not None
    assert session.result.max_possible_score is not None


def test_multiple_faces_counts_towards_the_limit(db_session, sitting):
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    ingest_beat(db_session, session, exam, _beat(faces_detected=2), state)
    _tab_switch(db_session, session, exam, state)
    assert enforce_violation_limit(db_session, session, exam) is False

    # Clear the latch so a second multiple-faces event can fire.
    ingest_beat(db_session, session, exam, _beat(faces_detected=1), state)
    ingest_beat(db_session, session, exam, _beat(faces_detected=2), state)

    assert enforce_violation_limit(db_session, session, exam) is True
    assert session.status == models.SessionStatus.terminated


def test_gaze_drift_alone_never_ends_a_sitting(db_session, sitting):
    """
    The weakest signal in the set, and one people trip by thinking. It raises
    the suspicion score for an examiner to read; it does not end an exam.
    """
    exam, session = sitting
    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")

    for _ in range(10):
        ingest_beat(db_session, session, exam, _beat(gaze_off_screen_ms=9_000), state)
        ingest_beat(db_session, session, exam, _beat(gaze_off_screen_ms=0), state)

    assert enforce_violation_limit(db_session, session, exam) is False
    assert session.status == models.SessionStatus.in_progress
    assert session.suspicion_score > 0


def test_reconnecting_does_not_reset_the_violation_count(db_session, sitting):
    """
    The obvious way to get unlimited warnings would be to close the tab and
    reopen it. Violations are counted from the persisted event log, not from
    the connection's own tally.
    """
    exam, session = sitting

    first = ConnectionState(session_id=session.id, connection_id="conn-first-0001")
    _tab_switch(db_session, session, exam, first)
    _tab_switch(db_session, session, exam, first)

    # A fresh connection with a fresh in-memory counter.
    second = ConnectionState(session_id=session.id, connection_id="conn-second-002")
    assert second.warnings_issued == 0

    _tab_switch(db_session, session, exam, second)

    assert proctoring.violation_count(db_session, session) == 3
    assert enforce_violation_limit(db_session, session, exam) is True


def test_the_limit_is_configurable_per_exam(db_session, sitting):
    exam, session = sitting
    exam.max_tab_switch_warnings = 5
    db_session.commit()

    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")
    for _ in range(4):
        _tab_switch(db_session, session, exam, state)

    assert violation_limit(exam) == 5
    assert enforce_violation_limit(db_session, session, exam) is False

    _tab_switch(db_session, session, exam, state)
    assert enforce_violation_limit(db_session, session, exam) is True


def test_ending_an_already_finished_sitting_is_a_no_op(db_session, sitting):
    exam, session = sitting
    session.status = models.SessionStatus.submitted
    db_session.commit()

    state = ConnectionState(session_id=session.id, connection_id="conn-abcdef123")
    for _ in range(5):
        _tab_switch(db_session, session, exam, state)

    assert enforce_violation_limit(db_session, session, exam) is False
    assert session.status == models.SessionStatus.submitted
