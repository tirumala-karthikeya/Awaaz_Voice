"""Phase 2 doors: voice notes, photos, and the spoken call.

Every endpoint returns the transcript (if any) and the flow state. No report is
saved here: the person checks the answers and saves through POST /submissions,
where AI-filled reports are marked for review. A voice note's audio is kept for the
reviewer (app.business_logic.recordings); photos and call audio are not.
"""
from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.business_logic import capture, confirm, flow_engine, recordings
from app.core.db import get_db
from app.core.ratelimit import ai_turns, tts_calls
from app.core.security import current_user
from app.models import User
from app.routes.reports import _template_for_user, as_dict
from app.services import speech
from app.services.errors import ProviderError, ProviderNotConfigured

router = APIRouter(tags=["capture"])
log = logging.getLogger("awaaz")

LANGS = flow_engine.LANGS


def _lang(value: str | None, user: User) -> str:
    lang = value or user.language
    if lang not in LANGS:
        raise HTTPException(422, f"language must be one of {LANGS}")
    return lang


def _read(upload: UploadFile, limit: int) -> bytes:
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "That file is too large.")
    return data


def _known(raw: str) -> dict:
    if len(raw) > 20_000:
        raise HTTPException(413, "Too much data in one turn.")
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError as e:
        raise HTTPException(422, "data must be a JSON object") from e
    if not isinstance(value, dict):
        raise HTTPException(422, "data must be a JSON object")
    return value


def _run(fn, what: str):
    """Turn provider and capture problems into messages a field user can act on."""
    try:
        return fn()
    except capture.CaptureError as e:
        raise HTTPException(e.status, e.message) from e
    except ProviderNotConfigured as e:
        raise HTTPException(503, f"{what} needs an AI service that is not set up on this server yet ({e}).") from e
    except ProviderError as e:
        log.warning("provider error during %s: %s", what, e)
        raise HTTPException(502, "The AI service did not answer. Try again in a minute.") from e
    except ValueError as e:
        log.warning("bad AI reply during %s: %s", what, e)
        raise HTTPException(502, "The AI reply could not be read. Try again.") from e


@router.post("/voice-notes/read")
def read_voice_note(
    template_code: str = Form(...),
    language: str | None = Form(None),
    data: str = Form("{}"),
    audio: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """A recorded voice note -> transcript + filled fields + what is still missing."""
    tpl = as_dict(_template_for_user(db, user, template_code))
    lang = _lang(language, user)
    known = flow_engine.apply_defaults(tpl, _known(data))
    blob = _read(audio, capture.MAX_AUDIO_BYTES)
    ai_turns.check(f"user:{user.id}")
    transcript, filled = _run(lambda: capture.read_voice(tpl, blob, lang, known), "Reading a voice note")
    # Kept so the reviewer can listen; send its id with the report (POST /submissions recording_id).
    recording_id = recordings.keep(db, user, blob, audio.content_type or "")
    db.commit()
    return {"transcript": transcript, "recording_id": recording_id, **flow_engine.evaluate(tpl, filled, lang).as_dict()}


@router.post("/photos/read")
def read_photo(
    template_code: str = Form(...),
    language: str | None = Form(None),
    data: str = Form("{}"),
    photo: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """A photo of a filled sheet or register page -> filled fields. The photo is not kept."""
    tpl = as_dict(_template_for_user(db, user, template_code))
    lang = _lang(language, user)
    known = flow_engine.apply_defaults(tpl, _known(data))
    blob = _read(photo, capture.MAX_IMAGE_BYTES)
    ai_turns.check(f"user:{user.id}")
    mime = (photo.content_type or "").split(";")[0]
    filled = _run(lambda: capture.read_photo(tpl, blob, mime, lang, known), "Reading a photo")
    return flow_engine.evaluate(tpl, filled, lang).as_dict()


@router.post("/flow/{code}/voice-turn")
def voice_turn(
    code: str,
    language: str | None = Form(None),
    data: str = Form("{}"),
    audio: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """One spoken turn of the call: what the person said -> next question or the read-back."""
    tpl = as_dict(_template_for_user(db, user, code))
    lang = _lang(language, user)
    known = flow_engine.apply_defaults(tpl, _known(data))
    blob = _read(audio, capture.MAX_AUDIO_BYTES)
    ai_turns.check(f"user:{user.id}")
    before = flow_engine.evaluate(tpl, known, lang)
    asked = before.next_field  # the question this spoken turn answers
    transcript, filled = _run(lambda: capture.read_voice(tpl, blob, lang, known, asked), "The call")
    after = flow_engine.evaluate(tpl, filled, lang)
    # A yes to the read-back: the page sends the report as it was read out.
    if confirmed := before.complete and confirm.confirms(transcript, after.data != before.data):
        after = before
    return {"transcript": transcript, "confirmed": confirmed, **after.as_dict()}


class SpeechIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=600)
    language: str | None = None


@router.post("/speech")
def speak(body: SpeechIn, user: User = Depends(current_user)):
    """Read a question or the read-back aloud, in the routed voice for the language."""
    lang = _lang(body.language, user)
    tts_calls.check(f"user:{user.id}")
    audio, mime = _run(lambda: speech.speak(body.text, lang), "Reading aloud")
    return Response(content=audio, media_type=mime, headers={"Cache-Control": "no-store"})
