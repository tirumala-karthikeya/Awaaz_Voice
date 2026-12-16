"""Which AI providers are configured - without ever returning a key."""
import time

import httpx
from fastapi import APIRouter, Depends

from app.business_logic.flow_engine import LANGS
from app.core.config import get_settings
from app.core.security import current_user
from app.models import User
from app.services.audio import ffmpeg_available

router = APIRouter(prefix="/system", tags=["system"])


def _stt_ready(provider: str, s) -> bool:
    return s.stt_ready(provider)


def _tts_ready(provider: str, s, lang: str | None = None) -> bool:
    return s.tts_ready(provider, lang)


_REACH: dict[str, tuple[float, bool]] = {}


def livekit_reachable(s) -> bool:
    """The LiveKit server answers (checked at most every 15 s), so the live call is not offered while it is down."""
    url = s.livekit_url or s.livekit_public_url
    hit = _REACH.get(url)
    if hit and time.monotonic() - hit[0] < 15:
        return hit[1]
    try:
        ok = httpx.get(url.replace("wss://", "https://").replace("ws://", "http://"), timeout=1.0).status_code < 500
    except httpx.HTTPError:
        ok = False
    _REACH[url] = (time.monotonic(), ok)
    return ok


def live_call_ready(lang: str, s=None) -> bool:
    """A live call needs LiveKit, ears (speech-to-text), a voice (text-to-speech) and the LLM.

    Ears and voice are checked exactly as the agent picks them (Settings.live_stt_chain and
    live_tts_chain), so a call is offered only when the agent can hear and speak in it."""
    s = s or get_settings()
    return (s.livekit_ready and bool(s.openrouter_api_key) and bool(s.live_stt_chain(lang))
            and bool(s.live_tts_chain(lang)) and livekit_reachable(s))


@router.get("/features")
def features():
    """Which ways of reporting work on this server, per language. Public: no keys or settings are returned."""
    s = get_settings()
    llm = bool(s.openrouter_api_key)
    live = {lang: live_call_ready(lang, s) for lang in LANGS}
    hear = {lang: llm and ffmpeg_available() and _stt_ready(s.stt_routes.get(lang, "deepgram"), s) for lang in LANGS}
    voice_out = {lang: _tts_ready(s.tts_provider(lang), s, lang) for lang in LANGS}
    return {
        "form": True,
        "photo": llm,
        "voice": hear,
        "call": hear,                # the call needs to hear; speaking the questions aloud is extra
        "call_speaks": voice_out,
        "call_live": live,
        "ask_ai": llm,          # typed questions in Ask; the suggested questions work without it
        # Asking by voice from the corner chat (answers are spoken in English): per language it listens in.
        "ask_call": {lang: live[lang] and bool(s.live_tts_chain("en")) for lang in LANGS},
        "summary_ai": llm,      # summaries are written from the figures only without it
    }


@router.get("/providers")
def providers(user: User = Depends(current_user)):
    s = get_settings()
    return {
        "openrouter": {"configured": bool(s.openrouter_api_key), "models": {
            "transcribe": s.model_transcribe, "extract": s.model_extract, "report": s.model_report, "agent": s.model_agent}},
        "deepgram": {"configured": bool(s.deepgram_api_key), "model": s.deepgram_model},
        "elevenlabs": {"configured": s.tts_ready("elevenlabs"), "model": s.elevenlabs_model},
        "sarvam": {"configured": bool(s.sarvam_api_key), "stt_model": s.sarvam_stt_model, "tts_model": s.sarvam_tts_model},
        "routing": {"stt": s.stt_routes, "tts": s.tts_routes},
        # What a live call uses per language, first choice first (the rest are backups mid-call).
        "live_call": {lang: {"stt": s.live_stt_chain(lang), "tts": s.live_tts_chain(lang)} for lang in LANGS},
        "ffmpeg": ffmpeg_available(),
    }
