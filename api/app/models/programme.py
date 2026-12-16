"""Programme setup lives in the database, not in code.

  programme  -> views (level-2 tabs) -> templates (fields, roles, validation,
  conditional questions, AI-call flow) ; indicators ; dashboard layout.

Seeded from app/seed/*.yaml; a later admin screen edits the same rows.
"""
from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JsonType


class Programme(Base):
    __tablename__ = "programmes"

    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | overview_only | archived (out of the setup)
    # [{code, name, kind: overview|module|templates, module?: "mip", layout?: {...}}]
    views: Mapped[list] = mapped_column(JsonType, default=list)
    # [{code, name, definition}]
    indicators: Mapped[list] = mapped_column(JsonType, default=list)


class ProgrammeSchool(Base):
    """Which schools are part of which programme (a school can be in several)."""

    __tablename__ = "programme_schools"

    programme_code: Mapped[str] = mapped_column(ForeignKey("programmes.code", ondelete="CASCADE"), primary_key=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id", ondelete="CASCADE"), primary_key=True)
    joined_on: Mapped[date | None] = mapped_column(Date, nullable=True)


class Template(Base):
    __tablename__ = "templates"

    code: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    version: Mapped[int] = mapped_column(Integer, default=1)
    # Shared modules (e.g. MIP) list several programmes.
    programmes: Mapped[list] = mapped_column(JsonType, default=list)
    view: Mapped[str] = mapped_column(String(60))
    roles: Mapped[list] = mapped_column(JsonType, default=list)
    channels: Mapped[list] = mapped_column(JsonType, default=list)  # voice | call | form | photo
    fields: Mapped[list] = mapped_column(JsonType, default=list)
    flow: Mapped[dict] = mapped_column(JsonType, default=dict)  # opening question, cross-field rules, read-back
    description: Mapped[str] = mapped_column(Text, default="")
