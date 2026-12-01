"""Lesson-video watch tracking and the quiz gate.

The player sends a heartbeat every few seconds while the video is playing:
    {position_seconds, duration_seconds, ended}
Watch time is credited from the PLAYBACK POSITION advancing, but never faster
than real time allows (max 2x speed) and never more than MAX_CREDIT_PER_BEAT
per heartbeat - so dragging the slider to the end, or leaving a tab idle, earns
nothing. A lesson's quiz unlocks once watched_seconds >= required_seconds
(VIDEO_WATCH_REQUIRED_RATIO x duration, 90% by default).
"""
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Lesson, Quiz, Student, VideoWatchProgress

MAX_CREDIT_PER_BEAT = 15.0   # seconds of credit allowed for one heartbeat
MAX_SPEED = 2.1              # allows 2x playback speed plus a little slack
MIN_DURATION, MAX_DURATION = 10, 4 * 3600


def required_seconds(duration: float) -> float:
    return round(max(duration, 0) * settings.VIDEO_WATCH_REQUIRED_RATIO, 1)


def get_row(db: Session, student_id: int, lesson_id: int) -> Optional[VideoWatchProgress]:
    return (
        db.query(VideoWatchProgress)
        .filter(VideoWatchProgress.student_id == student_id, VideoWatchProgress.lesson_id == lesson_id)
        .first()
    )


def lesson_video_done(db: Session, student_id: int, lesson: Optional[Lesson]) -> bool:
    """True if the lesson has no video, or the student has fully watched it."""
    if lesson is None or not lesson.video_url:
        return True
    row = get_row(db, student_id, lesson.id)
    return bool(row and row.completed)


def quiz_unlocked(db: Session, student_id: int, quiz: Quiz) -> bool:
    return lesson_video_done(db, student_id, quiz.lesson)


def record_heartbeat(
    db: Session, student: Student, lesson: Lesson, position: float,
    client_duration: float = 0.0, now: Optional[datetime] = None,
) -> VideoWatchProgress:
    now = now or datetime.utcnow()

    # Duration: trust the catalogue; fall back to the player's value once.
    if not lesson.video_duration_seconds and client_duration:
        lesson.video_duration_seconds = int(min(max(client_duration, MIN_DURATION), MAX_DURATION))
    duration = lesson.video_duration_seconds or 0

    row = get_row(db, student.id, lesson.id)
    if row is None:
        row = VideoWatchProgress(student_id=student.id, lesson_id=lesson.id, watched_seconds=0.0)
        db.add(row)
    row.duration_seconds = duration

    position = max(0.0, min(float(position), float(duration) if duration else float(position)))
    credit = 0.0
    if row.last_position_seconds is not None and row.last_heartbeat_at is not None:
        elapsed = max((now - row.last_heartbeat_at).total_seconds(), 0.0)
        advanced = position - row.last_position_seconds
        if advanced > 0:
            credit = min(advanced, elapsed * MAX_SPEED, MAX_CREDIT_PER_BEAT)
    row.watched_seconds = min((row.watched_seconds or 0.0) + credit, float(duration) if duration else 0.0)
    row.last_position_seconds = position
    row.last_heartbeat_at = now
    row.updated_at = now

    if duration and not row.completed and row.watched_seconds >= required_seconds(duration) - 0.5:
        row.completed = True
        row.completed_at = now
    db.commit()
    db.refresh(row)
    return row


def status_dict(row: Optional[VideoWatchProgress], lesson: Lesson, quiz_id: Optional[int]) -> dict:
    duration = lesson.video_duration_seconds or 0
    watched = row.watched_seconds if row else 0.0
    req = required_seconds(duration)
    completed = bool(row and row.completed)
    percent = 100.0 if completed else (round(min(100.0, 100 * watched / req), 1) if req else 0.0)
    return {
        "lesson_id": lesson.id,
        "watched_seconds": round(watched, 1),
        "duration_seconds": duration,
        "required_seconds": req,
        "watched_percent": percent,
        "completed": completed,
        "quiz_id": quiz_id,
        "quiz_unlocked": completed or not lesson.video_url,
    }
