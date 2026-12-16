"""Deepgram pre-recorded STT (Nova-3). The live call uses Deepgram streaming
through the LiveKit plugin in Phase 2; this client is for voice notes and the
accuracy test.

Kannada: pass language="kn" explicitly. Nova-3's "multi" (code-switching)
mode does not cover Kannada.
"""
from __future__ import annotations

import httpx

from app.core.config import Settings, get_settings
from app.services.errors import ProviderError, ProviderNotConfigured

URL = "https://api.deepgram.com/v1/listen"


class DeepgramClient:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()

    def transcribe(self, audio: bytes, mimetype: str = "audio/wav", language: str = "en") -> str:
        if not self.s.deepgram_api_key:
            raise ProviderNotConfigured("DEEPGRAM_API_KEY is not set")
        r = httpx.post(
            URL,
            params={"model": self.s.deepgram_model, "language": language, "smart_format": "true", "punctuate": "true"},
            headers={"Authorization": f"Token {self.s.deepgram_api_key}", "Content-Type": mimetype},
            content=audio,
            timeout=self.s.http_timeout_seconds,
        )
        if r.status_code >= 400:
            raise ProviderError("deepgram", r.status_code, r.text)
        alts = r.json()["results"]["channels"][0]["alternatives"]
        return (alts[0].get("transcript") or "").strip() if alts else ""
