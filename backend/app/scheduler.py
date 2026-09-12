"""
Server-side auto-submission.

When a sitting starts, a one-off APScheduler job is armed for its deadline.
When it fires, the paper is finalised and marked whether or not the candidate's
browser is still open — which is the point: a candidate who closes the laptop
at the two-minute mark must not end up with a sitting that stays open forever,
and one whose wifi dies must not be punished for it.

Two things guard the obvious failure modes:

  * A sweep runs every minute and finalises any sitting already past its
    deadline. APScheduler's default job store is in memory, so a process
    restart forgets every armed job; the sweep is what makes a restart
    mid-exam a non-event rather than a silent loss of every in-flight paper.
    It is also the safety net for a job that raised.

  * Jobs are keyed by session id with replace_existing=True, so re-arming
    after a reconnect replaces rather than duplicates.

The scheduler owns its own database sessions. The request-scoped session from
get_db is closed by the time a job fires, so a job that borrowed one would be
operating on a dead connection.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger

from . import models
from .auth import utcnow
from .database import SessionLocal

logger = logging.getLogger(__name__)

SWEEP_SECONDS = 60

# A job that fires while the process was busy or paused is still worth running
# well after its nominal time — the paper is over either way.
MISFIRE_GRACE_SECONDS = 3600

_scheduler: Optional[BackgroundScheduler] = None


def _job_id(session_id: int) -> str:
    return f"auto-submit-session-{session_id}"


def deadline_for(exam: models.Exam, session: models.ExamSession) -> Optional[datetime]:
    """
    Mirror of the deadline the attempt routes compute: the earlier of the
    candidate's own duration and the close of the exam window.
    """
    if session.started_at is None:
        return None
    deadline = session.started_at + timedelta(minutes=exam.duration_minutes)
    if exam.scheduled_end and exam.scheduled_end < deadline:
        deadline = exam.scheduled_end
    return deadline


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

def auto_submit_session(session_id: int) -> None:
    """
    Finalise one sitting whose clock has run out.

    Re-checks the state rather than trusting the schedule: between arming and
    firing the candidate has usually submitted by hand, and that is the common
    case, not an error.
    """
    db = SessionLocal()
    try:
        session = db.query(models.ExamSession).filter(models.ExamSession.id == session_id).first()
        if session is None:
            return
        if session.status != models.SessionStatus.in_progress:
            return

        exam = session.exam
        deadline = deadline_for(exam, session) if exam else None
        if deadline and utcnow() < deadline:
            # Fired early — the duration was extended after the job was armed.
            # Re-arm for the new deadline instead of submitting a live paper.
            schedule_auto_submit(session_id, deadline)
            return

        from .submission import finalise_session

        report = finalise_session(db, session, auto=True)
        logger.info(
            "Auto-submitted session %s: score=%s pending_review=%s",
            session_id,
            report.total_score,
            report.pending_review,
        )
    except Exception:  # noqa: BLE001 - a scheduler thread must never die
        logger.exception("Auto-submit failed for session %s", session_id)
        db.rollback()
    finally:
        db.close()


def sweep_expired_sessions() -> None:
    """
    Catch sittings whose armed job was lost or never ran.

    Deliberately dumb: find everything in progress and past its deadline, and
    push it through the same path. Cheap, because the filter is on an indexed
    status and in-progress sittings are a small set.
    """
    db = SessionLocal()
    try:
        in_flight = (
            db.query(models.ExamSession)
            .filter(
                models.ExamSession.status == models.SessionStatus.in_progress,
                models.ExamSession.started_at.isnot(None),
            )
            .all()
        )
        now = utcnow()
        for session in in_flight:
            exam = session.exam
            if exam is None:
                continue
            deadline = deadline_for(exam, session)
            if deadline and now >= deadline:
                logger.info("Sweep found expired session %s; finalising.", session.id)
                auto_submit_session(session.id)
    except Exception:  # noqa: BLE001
        logger.exception("Expired-session sweep failed")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

def start_scheduler() -> Optional[BackgroundScheduler]:
    """
    Start the process-wide scheduler. Idempotent.

    Set EXAMAI_DISABLE_SCHEDULER=1 to skip it. The test suite does: TestClient
    runs the lifespan, which would otherwise start a background thread holding
    its own SessionLocal — pointed at the real database, not the per-test one
    the fixtures override get_db with. The sweep would then run against dev
    data on every test.
    """
    global _scheduler
    if os.environ.get("EXAMAI_DISABLE_SCHEDULER") == "1":
        logger.info("Exam scheduler disabled by EXAMAI_DISABLE_SCHEDULER.")
        return None
    if _scheduler is not None and _scheduler.running:
        return _scheduler

    _scheduler = BackgroundScheduler(
        timezone="UTC",  # every timestamp in this application is UTC
        job_defaults={
            "coalesce": True,           # one run, not a backlog, after a pause
            "max_instances": 1,
            "misfire_grace_time": MISFIRE_GRACE_SECONDS,
        },
    )
    _scheduler.add_job(
        sweep_expired_sessions,
        trigger=IntervalTrigger(seconds=SWEEP_SECONDS),
        id="sweep-expired-sessions",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("Exam scheduler started; sweeping every %ss.", SWEEP_SECONDS)

    # Anything already past its deadline while the process was down.
    sweep_expired_sessions()
    return _scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None


def schedule_auto_submit(session_id: int, deadline: datetime) -> None:
    """
    Arm (or re-arm) the auto-submit job for one sitting.

    A no-op when the scheduler is not running, which is the case under the test
    client. The tests exercise auto_submit_session directly rather than waiting
    on wall-clock time.
    """
    if _scheduler is None or not _scheduler.running:
        return
    _scheduler.add_job(
        auto_submit_session,
        trigger=DateTrigger(run_date=deadline),
        args=[session_id],
        id=_job_id(session_id),
        replace_existing=True,
    )
    logger.debug("Armed auto-submit for session %s at %s", session_id, deadline.isoformat())


def cancel_auto_submit(session_id: int) -> None:
    """Disarm after a manual submit, so the job does not fire on a dead sitting."""
    if _scheduler is None or not _scheduler.running:
        return
    try:
        _scheduler.remove_job(_job_id(session_id))
    except Exception:  # noqa: BLE001 - already fired or never armed
        pass
