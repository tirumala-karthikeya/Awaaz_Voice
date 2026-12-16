"""Voice notes kept for the reviewer: keep on reading, attach on sending, delete when old.

The audio is kept so whoever checks a report can hear what was said, not only the
transcript (speech-to-text mishears words like "maths"). It is deleted RECORDING_DAYS
after it was recorded, and after a day if it was never sent with a report.
RECORDING_DAYS=0 keeps nothing. Live and tap-to-answer calls are never kept.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Recording, Submission, User
from app.services import audio as audio_svc

log = logging.getLogger("awaaz")

KEEP_UNSENT = timedelta(days=1)
MP3_BYTES_PER_SECOND = 32_000 // 8


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(at: datetime) -> datetime:
    return at if at.tzinfo else at.replace(tzinfo=UTC)  # SQLite gives back naive UTC


def keep_days() -> int:
    return max(0, get_settings().recording_days)


def keep(db: Session, user: User, audio: bytes, mime: str) -> int | None:
    """Store a voice note that was just read. Returns its id, to send with the report."""
    if not keep_days() or not audio:
        return None
    purge(db)
    try:
        audio, mime, seconds = audio_svc.to_mp3_mono(audio), "audio/mpeg", None
    except Exception:  # keep the browser's own file; it still plays, without a length
        log.warning("voice note kept as recorded (could not make an MP3)", exc_info=True)
        mime, seconds = (mime or "application/octet-stream").split(";")[0], 0
    rec = Recording(user_id=user.id, mime=mime[:60], audio=audio, created_at=_now(),
                    seconds=len(audio) // MP3_BYTES_PER_SECOND if seconds is None else seconds)  # as the player shows it
    db.add(rec)
    db.flush()
    return rec.id


def attach(db: Session, user: User, recording_id: int | None, sub: Submission) -> bool:
    """Link the person's own, unsent, still-kept voice note to the report they are sending."""
    if not recording_id:
        return False
    rec = db.get(Recording, recording_id)
    if rec is None or rec.user_id != user.id or rec.submission_id is not None or _expired(rec):
        return False
    rec.submission_id = sub.id
    return True


def for_submission(db: Session, sub: Submission) -> Recording | None:
    rec = db.query(Recording).filter(Recording.submission_id == sub.id).order_by(Recording.id.desc()).first()
    return None if rec is None or _expired(rec) else rec


def kept_until(rec: Recording) -> datetime:
    return _aware(rec.created_at) + timedelta(days=keep_days())


def _expired(rec: Recording) -> bool:
    limit = timedelta(days=keep_days()) if rec.submission_id else KEEP_UNSENT
    return _aware(rec.created_at) + limit <= _now()


def purge(db: Session) -> int:
    """Delete recordings past their time: unsent ones after a day, the rest after RECORDING_DAYS."""
    now = _now()
    unsent = delete(Recording).where(Recording.submission_id.is_(None), Recording.created_at < now - KEEP_UNSENT)
    old = delete(Recording).where(Recording.created_at < now - timedelta(days=keep_days()))
    return db.execute(unsent).rowcount + db.execute(old).rowcount
