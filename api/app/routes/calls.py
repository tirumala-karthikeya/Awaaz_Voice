"""Start a live call: a short-lived LiveKit token for one room with the Awaaz agent in it.

The browser joins with the token; LiveKit sends the Awaaz agent into the same room
(explicit dispatch, named in the token). What the call is about travels in the
token's signed dispatch metadata, so the browser cannot change it.
"""
from __future__ import annotations

import json
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from livekit import api as lk
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.business_logic import ask_call, dashboard
from app.business_logic.scoping import can_report_on, user_programmes
from app.core.config import get_settings
from app.core.db import get_db
from app.core.ratelimit import call_starts
from app.core.security import current_user
from app.models import User
from app.routes.capture import LANGS
from app.routes.reports import _template_for_user
from app.routes.system import live_call_ready

router = APIRouter(tags=["calls"])

JOIN_WINDOW = timedelta(minutes=5)  # the token only needs to work long enough to join


class CallIn(BaseModel):
    template_code: str
    programme_code: str
    school_id: int
    language: str | None = None


@router.post("/calls", status_code=201)
def start_call(body: CallIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    lang = body.language or user.language
    if lang not in LANGS:
        raise HTTPException(422, f"language must be one of {LANGS}")
    tpl = _template_for_user(db, user, body.template_code)
    if body.programme_code not in tpl.programmes:
        raise HTTPException(422, f"Template {tpl.code} is not part of programme {body.programme_code}")
    if "call" not in (tpl.channels or []):
        raise HTTPException(422, "This report type is not filled by a call.")
    if not can_report_on(db, user, body.school_id, body.programme_code):
        raise HTTPException(403, "You cannot report on this school")
    if not live_call_ready(lang, s):
        raise HTTPException(503, "The live call is not set up on this server yet. Use the tap-to-answer call instead.")
    call_starts.check(f"user:{user.id}")

    job = {"mode": "report", "template_code": tpl.code, "programme_code": body.programme_code,
           "school_id": body.school_id, "language": lang, "user_id": user.id, "max_minutes": s.call_max_minutes}
    return _call_token(user, job)


class AskCallIn(BaseModel):
    programme: str
    language: str | None = None


@router.post("/calls/ask", status_code=201)
def start_ask_call(body: AskCallIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Ask by voice from the corner chat: the same answers as POST /ask, read aloud."""
    s = get_settings()
    lang = body.language or user.language
    if lang not in LANGS:
        raise HTTPException(422, f"language must be one of {LANGS}")
    if body.programme not in _askable(db, user):
        raise HTTPException(403, "You cannot see this programme's dashboards")
    if not s.openrouter_api_key:
        raise HTTPException(503, "Asking by voice needs the AI service, which is not set up on this server.")
    if not (live_call_ready(lang, s) and s.live_tts_chain(ask_call.SPEAKS)):
        raise HTTPException(503, "The live call is not set up on this server yet. Type your question instead.")
    call_starts.check(f"user:{user.id}")
    job = {"mode": "ask", "programme_code": body.programme, "language": lang, "user_id": user.id,
           "max_minutes": s.call_max_minutes}
    return _call_token(user, job)


def _askable(db: Session, user: User) -> set[str]:
    """The programmes in the person's menu: their own, and "All programmes" when they have more than one."""
    codes = {p.code for p in user_programmes(db, user)}
    return codes | {dashboard.ALL} if len(codes) > 1 else codes


def _call_token(user: User, job: dict) -> dict:
    """A short-lived token for a new room, with the Awaaz agent sent in with `job` (signed, so fixed)."""
    s = get_settings()
    room = f"call-{secrets.token_urlsafe(12)}"
    token = (
        lk.AccessToken(s.livekit_api_key, s.livekit_api_secret)
        .with_identity(f"user-{user.id}-{secrets.token_hex(3)}")
        .with_name(user.name)
        .with_ttl(JOIN_WINDOW)
        # Join this one room and send microphone audio, plus typed answers (data). No camera or screen.
        # Whatever the browser later saves is checked again by POST /submissions.
        .with_grants(lk.VideoGrants(room_join=True, room=room, can_publish=True, can_subscribe=True,
                                    can_publish_data=True, can_publish_sources=["microphone"]))
        .with_room_config(lk.RoomConfiguration(
            empty_timeout=60, departure_timeout=10, max_participants=2,
            agents=[lk.RoomAgentDispatch(agent_name=s.livekit_agent_name, metadata=json.dumps(job))],
        ))
        .to_jwt()
    )
    return {"url": s.livekit_public_url or s.livekit_url, "token": token, "room": room,
            "max_minutes": s.call_max_minutes}
