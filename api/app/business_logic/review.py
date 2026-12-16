"""Who may see and check a report.

Seeing: the person who sent it, and anyone whose programmes and area cover
the school. Checking (approve, correct, reject): supervisors in that area,
never the person who sent it.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business_logic.scoping import scoped_schools_stmt, user_programmes
from app.models import School, Submission, User

REVIEWER_ROLES = ("crp", "brp", "programme_lead", "leadership", "admin")


def visible_programmes(db: Session, user: User) -> list[str]:
    return [p.code for p in user_programmes(db, user)]


def visible_school_ids(db: Session, user: User, programmes: list[str]):
    """A subquery of school ids this user may see, for use in `.in_()`."""
    return scoped_schools_stmt(user, programmes).with_only_columns(School.id).order_by(None)


def area_submissions_stmt(db: Session, user: User, programme: str | None = None):
    codes = visible_programmes(db, user)
    if programme:
        codes = [c for c in codes if c == programme]
    return select(Submission).where(
        Submission.programme_code.in_(codes),
        Submission.school_id.in_(visible_school_ids(db, user, codes)),
    )


def can_see(db: Session, user: User, sub: Submission) -> bool:
    if sub.user_id == user.id:
        return True
    stmt = area_submissions_stmt(db, user).where(Submission.id == sub.id)
    return db.scalars(stmt).first() is not None


def can_review(db: Session, user: User, sub: Submission) -> bool:
    return user.role in REVIEWER_ROLES and sub.user_id != user.id and can_see(db, user, sub)


def changes_between(before: dict, after: dict) -> dict:
    keys = set(before) | set(after)
    return {k: [before.get(k), after.get(k)] for k in sorted(keys) if before.get(k) != after.get(k)}
