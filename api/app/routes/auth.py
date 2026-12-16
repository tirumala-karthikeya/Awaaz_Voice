from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business_logic import audit, team
from app.business_logic.scoping import user_programmes
from app.core.config import get_settings
from app.core.db import get_db
from app.core.ratelimit import pin_logins
from app.core.security import current_user, issue_token, session_seconds
from app.models import GeoUnit, School, User

router = APIRouter(prefix="/auth", tags=["auth"])


class DemoLogin(BaseModel):
    user_id: int


class PinLogin(BaseModel):
    phone: str = Field(max_length=30)
    pin: str = Field(max_length=12)


class SetPin(BaseModel):
    pin: str = Field(max_length=12)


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
        "can_manage_team": team.can_manage(user),
    }


def _session(db: Session, user: User) -> dict:
    """What the BFF needs to set the cookie: the token and how long it lasts."""
    return {"token": issue_token(user, long=True), "expires_in": session_seconds(long=True), "user": user_out(db, user)}


@router.post("/login")
def login(body: PinLogin, db: Session = Depends(get_db)):
    pin_logins.check("phone:" + "".join(ch for ch in body.phone if ch.isdigit())[-10:])
    try:
        user = team.sign_in(db, body.phone, body.pin)
    except team.TeamError as e:
        raise HTTPException(e.status, str(e)) from e
    return _session(db, user)


@router.get("/invite/{token}")
def invite(token: str, db: Session = Depends(get_db)):
    try:
        return team.invite_view(db, token)
    except team.TeamError as e:
        raise HTTPException(e.status, str(e)) from e


@router.post("/invite/{token}/accept")
def accept_invite(token: str, body: SetPin, db: Session = Depends(get_db)):
    try:
        user = team.accept(db, token, body.pin)
    except team.TeamError as e:
        raise HTTPException(e.status, str(e)) from e
    return _session(db, user)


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
    return {"token": issue_token(user), "expires_in": session_seconds(), "user": user_out(db, user)}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_out(db, user)
