"""Team pages: members and invites per programme (admins and programme leads)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.business_logic import team
from app.core.db import get_db
from app.core.security import current_user
from app.models import User

router = APIRouter(prefix="/team", tags=["team"])


class InviteIn(BaseModel):
    name: str = Field(max_length=200)
    phone: str = Field(max_length=30)
    role: str
    scope_level: str
    scope_code: str = ""
    programmes: list[str] = Field(max_length=10)
    language: str = "en"


def _run(fn, *args):
    try:
        return fn(*args)
    except team.TeamError as e:
        raise HTTPException(e.status, str(e)) from e


@router.get("/options")
def options(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _run(team.options, db, user)


@router.get("/areas")
def areas(level: str, programme: str, q: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _run(team.areas, db, user, level, programme, q[:60])


@router.get("/members")
def members(programme: str, q: str = "", limit: int = 25, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _run(team.members, db, user, programme, q[:60], max(1, min(limit, 500)))


@router.get("/invites")
def invites(programme: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _run(team.invites, db, user, programme)


@router.post("/invites", status_code=201)
def create_invite(body: InviteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _run(team.create_invite, db, user, team.InviteRequest(**body.model_dump()))


@router.post("/invites/{invite_id}/renew")
def renew_invite(invite_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _run(team.renew_invite, db, user, invite_id)


@router.delete("/invites/{invite_id}", status_code=204)
def revoke_invite(invite_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _run(team.revoke_invite, db, user, invite_id)


@router.post("/members/{user_id}/reset-link")
def reset_link(user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _run(team.reset_link, db, user, user_id)


@router.delete("/members/{user_id}/programmes/{programme}")
def remove(user_id: int, programme: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _run(team.remove_from_programme, db, user, user_id, programme)
