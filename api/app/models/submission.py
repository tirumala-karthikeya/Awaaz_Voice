"""One report from the field, whichever door it came through.

Only counts and observations are stored: no student names. Photos are read and
then dropped; the transcript is kept for the reviewer. A voice note's audio is kept
(Recording) so the reviewer can listen, and deleted after RECORDING_DAYS. Call audio
is never kept.
"""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, LargeBinary, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JsonType

CHANNELS = ("voice", "call", "form", "photo")
STATUSES = ("draft", "submitted", "needs_review", "approved", "rejected")


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_code: Mapped[str] = mapped_column(ForeignKey("templates.code"), index=True)
    programme_code: Mapped[str] = mapped_column(ForeignKey("programmes.code"), index=True)
    view: Mapped[str] = mapped_column(String(60), index=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    channel: Mapped[str] = mapped_column(String(10), default="form")
    language: Mapped[str] = mapped_column(String(8), default="en")
    status: Mapped[str] = mapped_column(String(16), default="submitted", index=True)
    report_date: Mapped[date] = mapped_column(Date, index=True)
    data: Mapped[dict] = mapped_column(JsonType, default=dict)
    transcript: Mapped[str] = mapped_column(Text, default="")
    is_sample: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


REVIEW_DECISIONS = ("approve", "reject")


class SubmissionReview(Base):
    """A person's check of an AI-filled report. One row per decision, so the history stays."""
    __tablename__ = "submission_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    decision: Mapped[str] = mapped_column(String(10))
    note: Mapped[str] = mapped_column(Text, default="")
    changes: Mapped[dict] = mapped_column(JsonType, default=dict)  # {field: [before, after]}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Recording(Base):
    """A voice note's audio, for the reviewer to listen to (see app.business_logic.recordings).

    Kept from when it is read until RECORDING_DAYS later; one that is never sent with a
    report is deleted after a day."""
    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    submission_id: Mapped[int | None] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), index=True,
                                                      nullable=True)
    mime: Mapped[str] = mapped_column(String(60))
    audio: Mapped[bytes] = mapped_column(LargeBinary)
    seconds: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
