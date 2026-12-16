"""Schools and geography, loaded from IMIS (not UDISE).

Codes are denormalised onto each school so dashboard filters stay simple:
state > district > block > cluster > school.
"""
from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

GEO_LEVELS = ("state", "district", "block", "cluster", "school")


class GeoUnit(Base):
    __tablename__ = "geo_units"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    level: Mapped[str] = mapped_column(String(16), index=True)  # state | district | block | cluster
    parent_code: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)


class School(Base):
    __tablename__ = "schools"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    imis_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    state_code: Mapped[str] = mapped_column(String(64), index=True)
    district_code: Mapped[str] = mapped_column(String(64), index=True)
    block_code: Mapped[str] = mapped_column(String(64), index=True)
    cluster_code: Mapped[str] = mapped_column(String(64), index=True)
    management: Mapped[str] = mapped_column(String(40), default="government")
    lowest_grade: Mapped[int] = mapped_column(Integer, default=1)
    highest_grade: Mapped[int] = mapped_column(Integer, default=8)
    enrolment: Mapped[int] = mapped_column(Integer, default=0)

    def code_at(self, level: str) -> str:
        return {
            "state": self.state_code,
            "district": self.district_code,
            "block": self.block_code,
            "cluster": self.cluster_code,
            "school": self.imis_code,
        }[level]
