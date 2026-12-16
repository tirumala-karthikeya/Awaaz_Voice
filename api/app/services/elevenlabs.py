"""ElevenLabs TTS (Flash v2.5: low latency, ~0.5-1 credit per character on the
free tier's 10,000 monthly credits). Used for Hindi / English voice replies.
Kannada quality is not confirmed, so Kannada goes to Sarvam by default.
"""
from __future__ import annotations

import httpx

from app.core.config import Settings, get_settings
from app.services.errors import ProviderError, ProviderNotConfigured

BASE = "https://api.elevenlabs.io/v1"


class ElevenLabsClient:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()

    def speak(self, text: str, language: str = "en") -> bytes:
        if not self.s.elevenlabs_api_key:
            raise ProviderNotConfigured("ELEVENLABS_API_KEY is not set")
        voice = self.s.elevenlabs_voice(language)
        if not voice:
            raise ProviderNotConfigured("ELEVENLABS_VOICE_ID (or ELEVENLABS_VOICES for this language) is not set")
        r = httpx.post(
            f"{BASE}/text-to-speech/{voice}",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": self.s.elevenlabs_api_key, "Accept": "audio/mpeg"},
            json={"text": text, "model_id": self.s.elevenlabs_model, "language_code": language},
            timeout=self.s.http_timeout_seconds,
        )
        if r.status_code >= 400:
            raise ProviderError("elevenlabs", r.status_code, r.text)
        return r.content
