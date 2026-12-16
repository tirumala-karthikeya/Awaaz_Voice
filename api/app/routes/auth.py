from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business_logic import audit
from app.business_logic.scoping import user_programmes
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import current_user, issue_token
from app.models import GeoUnit, School, User

router = APIRouter(prefix="/auth", tags=["auth"])


class DemoLogin(BaseModel):
    user_id: int


def scope_label(db: Session, user: User) -> str:
    if user.scope_level == "all":
        return "All states"
    if user.scope_level == "school":
        school = db.scalars(select(School).where(School.imis_code == user.scope_code)).first()
        return school.name if school else user.scope_code
    unit = db.get(GeoUnit, user.scope_code)
    return unit.name if unit else user.scope_code


def user_out(db: Session, user: User) -> dict:
    return {
        "id": user.id, "name": user.name, "role": user.role, "language": user.language,
        "scope_level": user.scope_level, "scope_code": user.scope_code, "scope_label": scope_label(db, user),
        "demo_label": user.demo_label,
        "programmes": [p.code for p in user_programmes(db, user)],
    }


@router.get("/demo-users")
def demo_users(db: Session = Depends(get_db)):
    if not get_settings().demo_login:
        raise HTTPException(404, "Demo login is turned off")
    users = db.scalars(select(User).where(User.is_demo_login.is_(True)).order_by(User.id))
    return [user_out(db, u) for u in users]


@router.post("/demo-login")
def demo_login(body: DemoLogin, db: Session = Depends(get_db)):
    if not get_settings().demo_login:
        raise HTTPException(404, "Demo login is turned off")
    user = db.get(User, body.user_id)
    if user is None or not user.is_demo_login:
        raise HTTPException(404, "Unknown demo user")
    audit.record(db, user.id, "login", "user", user.id, method="demo")
    db.commit()
    return {"token": issue_token(user), "user": user_out(db, user)}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_out(db, user)
