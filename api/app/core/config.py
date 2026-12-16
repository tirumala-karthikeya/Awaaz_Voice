"""All settings come from environment variables (see ../../.env.example).

Secrets never reach the browser: the Next.js BFF calls this API server-side.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- core ---
    database_url: str = "sqlite:///./awaaz-dev.db"
    auth_secret: str = "dev-only-change-me"
    auth_token_hours: int = 12  # demo sessions
    session_days: int = 30      # phone + PIN sessions: long, for people who work offline for days
    invite_days: int = 7        # how long an invite or PIN-reset link works
    demo_login: bool = True  # show the "pick a demo user" login screen
    # Load made-up reports so the dashboards have something to show (a demo copy only). Off: the
    # dashboards show real reports alone, and startup removes any sample reports already loaded.
    sample_reports: bool = False
    cors_origins: str = "http://localhost:3000"

    # --- LLM: OpenRouter (same account style as IMIS / DIQ, but use a separate key with a spend limit) ---
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    model_transcribe: str = "openai/gpt-4o-transcribe"
    model_extract: str = "openai/gpt-4o-mini"
    model_report: str = "openai/gpt-4o-mini"
    model_agent: str = "openai/gpt-4o-mini"
    model_vision: str = "openai/gpt-4o-mini"  # reads photos of registers and paper sheets

    # --- speech-to-text / text-to-speech providers ---
    deepgram_api_key: str = ""
    deepgram_model: str = "nova-3"

    elevenlabs_api_key: str = ""
    elevenlabs_model: str = "eleven_flash_v2_5"
    elevenlabs_voice_id: str = ""
    # A voice per language, e.g. "hi:ID,en:ID"; a language missing here uses elevenlabs_voice_id.
    # Library voices need a paid ElevenLabs plan (the free plan answers 402); the default voices work on any plan.
    elevenlabs_voices: str = ""

    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = ""  # blank = Sarvam's default voice

    # Which provider handles which language. Kannada and Telugu go to Sarvam (ElevenLabs does not
    # speak either; Deepgram's Telugu is unproven). Languages missing from an .env override keep
    # these defaults. Kannada goes to Sarvam until the
    # week-1 accuracy test (app.tools.model_eval) says otherwise.
    stt_routing: str = "kn:sarvam,te:sarvam,hi:deepgram,en:deepgram"
    tts_routing: str = "kn:sarvam,te:sarvam,hi:elevenlabs,en:elevenlabs"

    # --- live call: LiveKit (self-hosted server or LiveKit Cloud) ---
    # livekit_url is where the agent worker connects; livekit_public_url is what the browser
    # connects to (they differ when the server runs next to the agent in Docker).
    livekit_url: str = ""
    livekit_public_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    livekit_agent_name: str = "awaaz-call"
    call_max_minutes: int = 10
    recording_days: int = 30          # voice notes are kept this long for the reviewer; 0 keeps none
    # The worker stops taking calls when the machine's CPU is this busy (0 to 1). LiveKit's 0.7 suits a
    # dedicated server; on a shared laptop a browser alone can cross it.
    agent_load_threshold: float = 0.7
    # How the live call decides someone has finished: "rules" (silence timed by the question asked, any
    # language; see call_agent.PAUSES) or "model" (LiveKit's end-of-turn model on top of those, which
    # knows English and Hindi but not Kannada or Telugu, and runs on the agent's CPU: ~450 MB, and it
    # timed out on a busy laptop).
    turn_detection: str = "rules"

    http_timeout_seconds: float = 60.0

    @property
    def livekit_ready(self) -> bool:
        return bool((self.livekit_public_url or self.livekit_url) and self.livekit_api_key and self.livekit_api_secret)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @staticmethod
    def _routing(value: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for pair in value.split(","):
            if ":" in pair:
                lang, provider = pair.split(":", 1)
                out[lang.strip()] = provider.strip()
        return out

    @property
    def stt_routes(self) -> dict[str, str]:
        return {**self._routing(type(self).model_fields["stt_routing"].default), **self._routing(self.stt_routing)}

    @property
    def tts_routes(self) -> dict[str, str]:
        return {**self._routing(type(self).model_fields["tts_routing"].default), **self._routing(self.tts_routing)}

    def stt_ready(self, provider: str) -> bool:
        return {"deepgram": bool(self.deepgram_api_key), "sarvam": bool(self.sarvam_api_key),
                "openrouter": bool(self.openrouter_api_key)}.get(provider, False)

    def elevenlabs_voice(self, lang: str | None = None) -> str:
        """The ElevenLabs voice for a language: its own from ELEVENLABS_VOICES, else ELEVENLABS_VOICE_ID."""
        return (self._routing(self.elevenlabs_voices).get(lang or "") or self.elevenlabs_voice_id).strip()

    def tts_ready(self, provider: str, lang: str | None = None) -> bool:
        if provider == "elevenlabs":
            voice = self.elevenlabs_voice(lang) if lang else (self.elevenlabs_voice_id or self.elevenlabs_voices)
            return bool(self.elevenlabs_api_key and voice)
        return provider == "sarvam" and bool(self.sarvam_api_key)

    def tts_provider(self, lang: str) -> str:
        """The routed voice for a language; if that one is not set up, another set-up provider that speaks it.

        So Sarvam reads Hindi and English questions aloud when ElevenLabs has no key or voice.
        """
        routed = self.tts_routes.get(lang, self.tts_routes.get("en", "elevenlabs"))
        if self.tts_ready(routed, lang):
            return routed
        return next((p for p, langs in TTS_LANGS.items() if lang in langs and self.tts_ready(p, lang)), routed)

    def live_stt_chain(self, lang: str, any_language: bool = True) -> list[str]:
        """The live call's ears, first choice first; the rest take over if one fails mid-call.

        any_language (what live calls use): Sarvam first, because it works out the language itself, so
        one call can move between English, Hindi, Kannada and Telugu. Otherwise the routed provider for
        the person's language comes first. Deepgram is only a backup where it is known to work (English,
        Hindi). OpenRouter cannot stream, so it is never used here.
        """
        routed = self.stt_routes.get(lang, "deepgram")
        order = ["sarvam", routed, "deepgram"] if any_language else [routed, "deepgram", "sarvam"]
        chain: list[str] = []
        for p in order:
            if p in chain or p not in STREAMING_STT or not self.stt_ready(p):
                continue
            if p == "deepgram" and p != routed and lang not in DEEPGRAM_LIVE_LANGS:
                continue
            chain.append(p)
        return chain

    def live_tts_chain(self, lang: str) -> list[str]:
        """The live call's voices for a language, first choice first; the rest take over if one fails."""
        first = self.tts_provider(lang)
        chain = [first] if self.tts_ready(first, lang) else []
        return chain + [p for p, langs in TTS_LANGS.items()
                        if p not in chain and lang in langs and self.tts_ready(p, lang)]


# Languages each voice provider speaks (Sarvam Bulbul v3; ElevenLabs Flash v2.5 has no Kannada or Telugu).
TTS_LANGS = {
    "sarvam": {"en", "hi", "kn", "te", "ta", "ml", "mr", "bn", "gu", "pa", "or"},
    "elevenlabs": {"en", "hi", "ta"},
}
STREAMING_STT = ("sarvam", "deepgram")  # live calls need streaming speech-to-text
DEEPGRAM_LIVE_LANGS = {"en", "hi"}      # where Deepgram is trusted as a backup (its Kannada and Telugu are unproven)


@lru_cache
def get_settings() -> Settings:
    return Settings()
