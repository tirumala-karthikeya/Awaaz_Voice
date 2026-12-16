"""Field users and staff, loaded from IMIS.

A user sees only what their role and geography scope allow:
  scope_level = all | state | district | block | cluster | school
  scope_code  = the IMIS code at that level (empty for "all")
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JsonType

ROLES = ("teacher", "head_teacher", "crp", "brp", "programme_lead", "leadership", "admin")
# Roles that look at dashboards across many schools (others mostly report).
VIEWER_ROLES = ("programme_lead", "leadership", "admin", "brp", "crp")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    imis_user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32), index=True)
    language: Mapped[str] = mapped_column(String(8), default="en")  # en | hi | kn
    scope_level: Mapped[str] = mapped_column(String(16), default="school")
    scope_code: Mapped[str] = mapped_column(String(64), default="")
    phone_masked: Mapped[str] = mapped_column(String(20), default="")
    is_demo_login: Mapped[bool] = mapped_column(Boolean, default=False)
    demo_label: Mapped[str] = mapped_column(String(120), default="")


class UserProgramme(Base):
    __tablename__ = "user_programmes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    programme_code: Mapped[str] = mapped_column(ForeignKey("programmes.code", ondelete="CASCADE"), primary_key=True)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str] = mapped_column(String(64), default="")
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    detail: Mapped[dict] = mapped_column(JsonType, default=dict)
