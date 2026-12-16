"""Field users and staff, loaded from IMIS.

A user sees only what their role and geography scope allow:
  scope_level = all | state | district | block | cluster | school
  scope_code  = the IMIS code at that level (empty for "all")
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func, text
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

    # Sign-in (phone + PIN). People imported from IMIS have no phone or PIN until they accept an invite.
    phone: Mapped[str | None] = mapped_column(String(16), unique=True, index=True, nullable=True)  # +91XXXXXXXXXX
    pin_hash: Mapped[str] = mapped_column(String(200), default="", server_default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    # Bumped to sign someone out everywhere (new PIN, removed): older session tokens stop working.
    session_version: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    failed_pins: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserProgramme(Base):
    __tablename__ = "user_programmes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    programme_code: Mapped[str] = mapped_column(ForeignKey("programmes.code", ondelete="CASCADE"), primary_key=True)


class Invite(Base):
    """A link that lets someone set their PIN: to join (a new person, or a new programme for
    someone already signed up) or to reset a forgotten PIN. Only the token's hash is kept."""

    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(8), default="join")  # join | reset
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(16), index=True)
    role: Mapped[str] = mapped_column(String(32))
    scope_level: Mapped[str] = mapped_column(String(16))
    scope_code: Mapped[str] = mapped_column(String(64), default="")
    language: Mapped[str] = mapped_column(String(8), default="en")
    programmes: Mapped[list] = mapped_column(JsonType, default=list)
    invited_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)  # None: set-up script
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str] = mapped_column(String(64), default="")
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    detail: Mapped[dict] = mapped_column(JsonType, default=dict)
