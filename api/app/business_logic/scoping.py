"""Who sees what.

  role + geography scope (from IMIS) + programme membership
A BRP for Block A sees Block A schools only; a head teacher sees their school;
leadership sees everything. Filters chosen on the dashboard can only narrow
this, never widen it.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Programme, ProgrammeSchool, School, Template, User, UserProgramme

SCOPE_COLUMN = {
    "state": School.state_code,
    "district": School.district_code,
    "block": School.block_code,
    "cluster": School.cluster_code,
    "school": School.imis_code,
}


@dataclass
class GeoFilter:
    state: str | None = None
    district: str | None = None
    block: str | None = None
    cluster: str | None = None

    def apply(self, stmt):
        for level in ("state", "district", "block", "cluster"):
            value = getattr(self, level)
            if value:
                stmt = stmt.where(SCOPE_COLUMN[level] == value)
        return stmt


def user_programmes(db: Session, user: User) -> list[Programme]:
    if user.role in ("leadership", "admin"):
        stmt = select(Programme)
    else:
        stmt = select(Programme).join(UserProgramme, UserProgramme.programme_code == Programme.code).where(
            UserProgramme.user_id == user.id
        )
    return list(db.scalars(stmt.where(Programme.status != "archived").order_by(Programme.sort_order)))


def scoped_schools_stmt(user: User, programme_codes: list[str] | None = None, geo: GeoFilter | None = None):
    stmt = select(School)
    if user.scope_level != "all":
        stmt = stmt.where(SCOPE_COLUMN[user.scope_level] == user.scope_code)
    if programme_codes is not None:
        ids = select(ProgrammeSchool.school_id).where(ProgrammeSchool.programme_code.in_(programme_codes))
        stmt = stmt.where(School.id.in_(ids))
    if geo:
        stmt = geo.apply(stmt)
    return stmt.order_by(School.block_code, School.cluster_code, School.name)


def scoped_schools(db: Session, user: User, programme_codes: list[str] | None = None,
                   geo: GeoFilter | None = None) -> list[School]:
    return list(db.scalars(scoped_schools_stmt(user, programme_codes, geo)))


def can_report_on(db: Session, user: User, school_id: int, programme_code: str) -> bool:
    stmt = scoped_schools_stmt(user, [programme_code]).where(School.id == school_id)
    return db.scalars(stmt).first() is not None


def templates_for(db: Session, user: User, programme_code: str | None = None, view: str | None = None) -> list[Template]:
    allowed = {p.code for p in user_programmes(db, user)}
    out = []
    for tpl in db.scalars(select(Template).order_by(Template.code)):
        progs = [p for p in tpl.programmes if p in allowed]
        if not progs:
            continue
        if programme_code and programme_code not in progs:
            continue
        if view and tpl.view != view:
            continue
        if user.role not in tpl.roles and user.role not in ("admin",):
            continue
        out.append(tpl)
    return out
