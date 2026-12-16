"""OpenRouter: one key for the LLM (extraction, reports, the call agent) and
for batch transcription of recorded voice notes.

Docs: https://openrouter.ai/docs  (chat completions + POST /audio/transcriptions)
Live-call speech is NOT done here: OpenRouter has no streaming STT, so the call
uses Deepgram / Sarvam directly (Phase 2, LiveKit agent).
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

import httpx

from app.core.config import Settings, get_settings
from app.services.errors import ProviderError, ProviderNotConfigured


@dataclass
class ChatResult:
    content: str
    model: str
    usage: dict
    latency_ms: int


class OpenRouterClient:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()

    def _headers(self) -> dict[str, str]:
        if not self.s.openrouter_api_key:
            raise ProviderNotConfigured("OPENROUTER_API_KEY is not set")
        # X-Title shows up in the OpenRouter dashboard so Awaaz spend is easy to find.
        return {"Authorization": f"Bearer {self.s.openrouter_api_key}", "X-Title": "Awaaz"}

    def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        json_schema: dict | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1200,
    ) -> ChatResult:
        body: dict = {
            "model": model or self.s.model_extract,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "report", "strict": True, "schema": json_schema},
            }
        started = time.perf_counter()
        r = httpx.post(
            f"{self.s.openrouter_base_url}/chat/completions",
            headers=self._headers(),
            json=body,
            timeout=self.s.http_timeout_seconds,
        )
        if r.status_code >= 400:
            raise ProviderError("openrouter", r.status_code, r.text)
        payload = r.json()
        return ChatResult(
            content=payload["choices"][0]["message"]["content"] or "",
            model=payload.get("model", body["model"]),
            usage=payload.get("usage", {}),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    def chat_json(self, messages: list[dict], json_schema: dict, model: str | None = None) -> dict:
        result = self.chat(messages, model=model, json_schema=json_schema)
        return parse_json_reply(result.content)

    def transcribe(self, audio: bytes, filename: str, language: str | None = None, model: str | None = None) -> str:
        """Batch STT for a recorded voice note (multipart, like OpenAI's API).

        `language` is ISO-639-1 (en, hi, kn). Whether a model handles Kannada
        well is exactly what app.tools.model_eval measures.
        """
        data = {"model": model or self.s.model_transcribe}
        if language:
            data["language"] = language
        r = httpx.post(
            f"{self.s.openrouter_base_url}/audio/transcriptions",
            headers=self._headers(),
            data=data,
            files={"file": (filename, audio)},
            timeout=self.s.http_timeout_seconds,
        )
        if r.status_code >= 400:
            raise ProviderError("openrouter", r.status_code, r.text)
        return (r.json().get("text") or "").strip()


def parse_json_reply(content: str) -> dict:
    """Models sometimes wrap JSON in ``` fences even when asked not to."""
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"no JSON object in model reply: {content[:200]!r}")
    return json.loads(text[start : end + 1])
