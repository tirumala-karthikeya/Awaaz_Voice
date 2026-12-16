"""One place that decides which provider handles which language.

Routing comes from STT_ROUTING / TTS_ROUTING, e.g.
  STT_ROUTING=kn:sarvam,hi:deepgram,en:deepgram
so switching Kannada to Deepgram after the accuracy test is a config change.
Provider names: deepgram | sarvam | openrouter (STT); elevenlabs | sarvam (TTS).
"""
from __future__ import annotations

from app.core.config import Settings, get_settings
from app.services.deepgram import DeepgramClient
from app.services.elevenlabs import ElevenLabsClient
from app.services.openrouter import OpenRouterClient
from app.services.sarvam import SarvamClient

STT_PROVIDERS = ("deepgram", "sarvam", "openrouter")
TTS_PROVIDERS = ("elevenlabs", "sarvam")


def stt_provider_for(language: str, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    return s.stt_routes.get(language, s.stt_routes.get("en", "deepgram"))


def tts_provider_for(language: str, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    return s.tts_provider(language)


def transcribe(wav: bytes, language: str, provider: str | None = None, model: str | None = None,
               settings: Settings | None = None) -> str:
    """`wav` should already be 16 kHz mono WAV (see services.audio)."""
    s = settings or get_settings()
    provider = provider or stt_provider_for(language, s)
    if provider == "deepgram":
        return DeepgramClient(s).transcribe(wav, "audio/wav", language)
    if provider == "sarvam":
        return SarvamClient(s).transcribe(wav, "note.wav", language)
    if provider == "openrouter":
        return OpenRouterClient(s).transcribe(wav, "note.wav", language, model=model)
    raise ValueError(f"unknown STT provider {provider!r}; use one of {STT_PROVIDERS}")


def speak(text: str, language: str, provider: str | None = None, settings: Settings | None = None) -> tuple[bytes, str]:
    """Returns (audio bytes, mime type)."""
    s = settings or get_settings()
    provider = provider or tts_provider_for(language, s)
    if provider == "elevenlabs":
        return ElevenLabsClient(s).speak(text, language), "audio/mpeg"
    if provider == "sarvam":
        return SarvamClient(s).speak(text, language), "audio/wav"
    raise ValueError(f"unknown TTS provider {provider!r}; use one of {TTS_PROVIDERS}")
