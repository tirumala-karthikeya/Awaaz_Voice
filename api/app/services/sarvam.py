"""Sarvam AI - Indian-language STT (Saaras) and TTS (Bulbul). Default for
Kannada until the accuracy test says otherwise.

Docs: https://docs.sarvam.ai  (POST /speech-to-text, POST /text-to-speech)
Auth header: api-subscription-key. Language codes are BCP-47: kn-IN, hi-IN, en-IN.
The sync STT endpoint is meant for short clips (~30 s); longer notes are split
before sending (Phase 2) or go to Sarvam's batch API.
"""
from __future__ import annotations

import base64

import httpx

from app.core.config import Settings, get_settings
from app.services.errors import ProviderError, ProviderNotConfigured

BASE = "https://api.sarvam.ai"
LANG = {"kn": "kn-IN", "hi": "hi-IN", "en": "en-IN", "ta": "ta-IN", "te": "te-IN", "mr": "mr-IN", "or": "od-IN"}


def bcp47(lang: str) -> str:
    return LANG.get(lang, lang if "-" in lang else "unknown")


class SarvamClient:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()

    def _headers(self) -> dict[str, str]:
        if not self.s.sarvam_api_key:
            raise ProviderNotConfigured("SARVAM_API_KEY is not set")
        return {"api-subscription-key": self.s.sarvam_api_key}

    def transcribe(self, audio: bytes, filename: str = "note.wav", language: str = "kn") -> str:
        r = httpx.post(
            f"{BASE}/speech-to-text",
            headers=self._headers(),
            data={"model": self.s.sarvam_stt_model, "language_code": bcp47(language), "mode": "transcribe"},
            files={"file": (filename, audio)},
            timeout=self.s.http_timeout_seconds,
        )
        if r.status_code >= 400:
            raise ProviderError("sarvam", r.status_code, r.text)
        return (r.json().get("transcript") or "").strip()

    def speak(self, text: str, language: str = "kn") -> bytes:
        body: dict = {"text": text, "target_language_code": bcp47(language), "model": self.s.sarvam_tts_model}
        if self.s.sarvam_tts_speaker:
            body["speaker"] = self.s.sarvam_tts_speaker
        r = httpx.post(f"{BASE}/text-to-speech", headers=self._headers(), json=body, timeout=self.s.http_timeout_seconds)
        if r.status_code >= 400:
            raise ProviderError("sarvam", r.status_code, r.text)
        audios = r.json().get("audios") or []
        return base64.b64decode(audios[0]) if audios else b""
