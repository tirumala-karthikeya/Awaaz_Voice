"""A programme summary drafted from the dashboard figures (Phase 4).

Each section keeps the facts it was written from, so a reader can check every number.
"""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JsonType

SUMMARY_STATUSES = ("draft", "checked")


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    programme_code: Mapped[str] = mapped_column(ForeignKey("programmes.code"), index=True)
    area_level: Mapped[str] = mapped_column(String(16), default="")   # "", block or cluster
    area_code: Mapped[str] = mapped_column(String(64), default="")
    area_name: Mapped[str] = mapped_column(String(200), default="")
    period_from: Mapped[date] = mapped_column(Date)
    period_to: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(200))
    # [{key, heading, body, facts: [str], source: ai|figures, note, edited, link}]
    sections: Mapped[list] = mapped_column(JsonType, default=list)
    writer: Mapped[str] = mapped_column(String(10), default="figures")  # ai | figures
    model: Mapped[str] = mapped_column(String(80), default="")
    sample_data: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
