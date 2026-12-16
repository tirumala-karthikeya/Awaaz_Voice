"""The live call worker picks streaming speech providers per language (needs: uv sync --extra agent)."""
import pytest

pytest.importorskip("livekit.agents")

from app.agent.call_agent import make_stt, make_tts, provider_name  # noqa: E402
from app.core.config import Settings  # noqa: E402


def settings(**keys) -> Settings:
    base = {"deepgram_api_key": "", "sarvam_api_key": "", "elevenlabs_api_key": "", "elevenlabs_voice_id": "",
            "openrouter_api_key": ""}
    return Settings(_env_file=None, **{**base, **keys})


def test_no_keys_means_a_text_only_call():
    s = settings()
    assert make_stt("kn", s) is None and make_tts("kn", s) is None
    assert make_stt("en", s) is None and make_tts("en", s) is None


def test_routing_follows_the_settings():
    s = settings(deepgram_api_key="d", sarvam_api_key="s", elevenlabs_api_key="e", elevenlabs_voice_id="v")
    assert provider_name(make_stt("kn", s)) == "sarvam"           # Deepgram is no backup for Kannada
    assert provider_name(make_stt("hi", s)) == "deepgram>sarvam"  # routed first, the other one as backup
    assert provider_name(make_tts("kn", s)) == "sarvam"           # ElevenLabs does not speak Kannada
    assert provider_name(make_tts("en", s)) == "elevenlabs>sarvam"


def test_live_calls_have_a_backup_for_each_direction():
    """Sarvam hears and speaks every language; if it fails mid-call, English and Hindi carry on."""
    s = settings(deepgram_api_key="d", sarvam_api_key="s", elevenlabs_api_key="e", elevenlabs_voice_id="v",
                 tts_routing="en:sarvam,hi:sarvam")
    ears = make_stt("en", s, any_language=True)
    assert provider_name(ears) == "sarvam>deepgram"
    assert ears._stt_instances[0]._opts.language == "unknown"  # still works out the language itself
    assert provider_name(make_stt("te", s, any_language=True)) == "sarvam"
    assert provider_name(make_tts("hi", s)) == "sarvam>elevenlabs"
    assert provider_name(make_tts("te", s)) == "sarvam"


def test_each_language_can_have_its_own_elevenlabs_voice():
    s = settings(sarvam_api_key="s", elevenlabs_api_key="e", elevenlabs_voices="hi:HINDI,en:ENGLISH",
                 tts_routing="en:sarvam,hi:sarvam")
    assert make_tts("hi", s)._tts_instances[1]._opts.voice_id == "HINDI"
    assert make_tts("en", s)._tts_instances[1]._opts.voice_id == "ENGLISH"


def test_elevenlabs_needs_a_voice_and_openrouter_cannot_stream():
    s = settings(elevenlabs_api_key="e", openrouter_api_key="o", stt_routing="en:openrouter")
    assert make_tts("en", s) is None
    assert make_stt("en", s) is None


def test_asking_by_voice_hears_any_of_the_four_languages():
    s = settings(deepgram_api_key="d", sarvam_api_key="s")
    ears = make_stt("en", s, any_language=True)  # an English profile can still ask in Telugu
    assert provider_name(ears) == "sarvam>deepgram" and ears._stt_instances[0]._opts.language == "unknown"
    # Without Sarvam it falls back to the profile language's own speech-to-text.
    assert type(make_stt("en", settings(deepgram_api_key="d"), any_language=True)).__module__.startswith(
        "livekit.plugins.deepgram")


def test_spoken_text_has_no_letterless_pieces():
    """Sarvam's live voice refused a lone closing quote after a question mark (HTTP 400), cutting answers short."""
    from app.agent.call_agent import speakable
    said = speakable('I cannot answer that. For example: “Which block?” or "How many?"\n- one *two*')
    assert said == "I cannot answer that. For example: Which block? or How many? - one two"
    assert speakable("The teacher’s goal") == "The teacher’s goal"  # apostrophes stay


def test_an_okay_over_the_read_back_is_passed_on_as_cut_short():
    """Sending a report must not hang on an "okay" said while Awaaz is still reading it out."""
    import asyncio
    from types import SimpleNamespace

    from app.agent.call_agent import VoiceAgent

    turns = []

    class Flow:
        def turn(self, text, **kw):
            turns.append((text, kw))
            return SimpleNamespace(say="", ended=False, message=lambda: {"type": "turn"})

    async def publish(_):
        pass

    def handle(done, interrupted):
        return SimpleNamespace(done=lambda: done, interrupted=interrupted)

    class Quiet(VoiceAgent):
        session = SimpleNamespace(tts=None)

    agent = Quiet(Flow(), publish, "Okay.", "test")

    async def run():
        for h in (handle(True, False), handle(True, True), handle(False, False)):
            agent.readback = h
            await agent.answer("okay")
        await agent.answer("yes")  # the question was asked again in between
        agent.readback = handle(False, True)
        await agent.answer("yes", typed=True)

    asyncio.run(run())
    cut = {"cut_short": True}
    assert turns == [("okay", {}), ("okay", cut), ("okay", cut), ("yes", {}), ("yes", {})]


def test_each_turn_logs_where_the_time_went(caplog):
    """Per-turn timing: end of speech -> turn decided, final words, reading the turn, and the wait for a sound."""
    import asyncio
    import logging
    from types import SimpleNamespace

    from livekit.agents import StopResponse

    from app.agent.call_agent import VoiceAgent

    class Flow:
        def turn(self, text, **kw):
            return SimpleNamespace(say="", ended=False, ok=True, message=lambda: {"type": "turn"})

    async def publish(_):
        pass

    class Quiet(VoiceAgent):
        session = SimpleNamespace(tts=None)

    agent = Quiet(Flow(), publish, "Okay.", "test")
    msg = SimpleNamespace(text_content="three", metrics={"end_of_turn_delay": 0.91, "transcription_delay": 0.32,
                                                         "stopped_speaking_at": __import__("time").time() - 1.5})
    caplog.set_level(logging.INFO, logger="awaaz.call")

    async def run():
        with pytest.raises(StopResponse):  # the flow has already replied
            await agent.on_user_turn_completed(None, msg)
        agent.on_speaking()
        agent.on_speaking()  # a second sound in the same turn is not a new wait
        await agent.answer("four", typed=True)

    asyncio.run(run())
    turns = [r for r in caplog.records if r.getMessage() == "turn timing"]
    assert (turns[0].eou_ms, turns[0].transcript_ms, turns[0].typed) == (910, 320, False)
    assert (turns[1].eou_ms, turns[1].typed) == (None, True)  # typed answers have no speech timing
    waits = [r.wait_ms for r in caplog.records if r.getMessage() == "first sound"]
    assert len(waits) == 1 and 1400 <= waits[0] <= 3000


def test_call_timings_sums_up_the_logs():
    from app.tools.call_timings import parse, report
    lines = ['2026-12-14T10:00:00Z {"message": "turn timing", "eou_ms": 900, "think_ms": 1200, "acked": true, "typed": false, "ai": true}',
             '{"message": "turn timing", "eou_ms": 1100, "think_ms": 4, "acked": false, "typed": false, "ai": false}',
             '{"message": "first sound", "wait_ms": 1800}', 'not json',
             '{"message": "voice timing", "ttfb_ms": 350, "provider": "livekit.plugins.sarvam.tts"}',
             '{"message": "tts provider failed, using the next one", "provider": "sarvam"}']
    out = report(parse(lines))
    assert "1800ms" in out and "1000ms" in out  # wait, and the median end-of-turn
    assert "1 of 2" in out and "provider failed" in out
    llm_line = next(line for line in out.splitlines() if "with the LLM" in line)
    plain_line = next(line for line in out.splitlines() if "without it" in line)
    assert "1200ms" in llm_line and "4ms" in plain_line


def test_the_wait_for_an_answer_follows_the_question():
    from types import SimpleNamespace

    from app.agent.call_agent import PAUSES, VoiceAgent

    changes = []
    session = SimpleNamespace(tts=None, vad=SimpleNamespace(update_options=lambda **kw: changes.append(("vad", kw))),
                              update_options=lambda **kw: changes.append(("session", kw)))

    class Agent(VoiceAgent):
        pass
    Agent.session = session  # stand-in for the running session

    agent = Agent(None, None, "Okay.", "test")
    agent.listen_for("short")
    agent.listen_for("short")  # no change, nothing sent
    agent.listen_for("long")
    agent.listen_for("nonsense")
    assert changes == [("vad", {"min_silence_duration": PAUSES["short"][0]}),
                       ("session", {"endpointing_opts": {"min_delay": PAUSES["short"][1]}}),
                       ("vad", {"min_silence_duration": PAUSES["long"][0]}),
                       ("session", {"endpointing_opts": {"min_delay": PAUSES["long"][1]}})]
    assert agent.listening == "long"
