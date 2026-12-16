"""Awaaz live calls: a LiveKit Agents worker.

    uv sync --extra agent
    python -m app.agent.call_agent dev      # local, reloads on change
    python -m app.agent.call_agent start    # production

Two kinds of call, chosen by the token's dispatch metadata ("mode"):

- "report" (Report > Talk to Awaaz): asks the template's questions and fills the report.
  Each finished turn goes to app.business_logic.live_call.
- "ask" (the corner chat's Talk button): answers questions about the dashboards.
  Each finished turn goes to app.business_logic.ask_call.

LiveKit streams the audio both ways: voice activity and turn detection, streaming
speech-to-text (Settings.live_stt_chain: Sarvam, which works out the language itself, with
Deepgram as the backup for English and Hindi) and speech (Settings.live_tts_chain: the routed
voice, with any other set-up voice for that language as the backup). When a provider fails
mid-call, LiveKit's FallbackAdapter moves to the next one and keeps checking the first.
There is no free-form LLM text in the loop: the AI only fills the report or picks the
dashboard measure, so a call cannot drift.

Timing: each turn logs "turn timing" (end of speech -> turn decided, final words, reading the
turn), "first sound" (end of speech -> Awaaz starts talking: what the person waits through), and
each spoken line logs "voice timing" (time to first audio). app.tools.call_timings sums them up.

Latency (after Xpectrum's voice agents):
- Silero VAD loads once per process (prewarm), and one process is kept idle and ready.
- Speech-to-text and speech connections are opened while the job loads, before joining.
- The end of a turn depends on the question (PAUSES): after the opening question or one for free
  text, a pause of up to 1.2s mid-sentence does not end the answer; otherwise 0.5s of silence and the
  speech-to-text's final words do (0.77-0.86s after the person stops, measured with Sarvam). Silence
  only, timed per question, in every language: LiveKit's end-of-turn model knows English and Hindi
  but not Kannada or Telugu, and on a busy machine it timed out (Settings.turn_detection="model" turns it on).
- Talking over Awaaz pauses it after 0.3s of speech (LiveKit's default is 0.5s): 0.55s in all, measured.
- Talking while it works out a reply drops that reply; the answer to the new words comes next.
- The fixed lines ("Okay.", "Please say it again", a check-in) are made into audio once
  at the start, so they play at once.
- When a turn takes longer than ACK_AFTER to read, Awaaz says "Okay." first.

Nudges: after NUDGE_AFTER seconds with nobody speaking, Awaaz checks in (the first
check-in repeats the question); after MAX_NUDGES unanswered check-ins it ends the call.

The browser gets each turn on the "awaaz.call" data topic. Nothing is saved here and no
audio is recorded (record=False).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    StopResponse,
    cli,
    room_io,
)
from livekit.agents import stt as lk_stt
from livekit.agents import tts as lk_tts
from livekit.agents.llm import ChatContext, ChatMessage
from livekit.agents.metrics import TTSMetrics
from livekit.agents.voice.events import UserStateChangedEvent
from livekit.plugins import deepgram, elevenlabs, sarvam, silero

from app.business_logic import ask, ask_call, audit, live_call
from app.business_logic.ask_call import AskFlow
from app.business_logic.live_call import ACK_AFTER, NUDGE_AFTER, CallFlow
from app.core.config import Settings, get_settings
from app.core.db import SessionLocal
from app.models import Template, User
from app.routes.reports import as_dict
from app.services.openrouter import OpenRouterClient
from app.services.sarvam import bcp47

log = logging.getLogger("awaaz.call")

# Without LiveKit's end-of-turn model, do not load its weights into every call process (~450 MB).
if get_settings().turn_detection != "model":
    os.environ.setdefault("LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE", "0")

TOPIC = "awaaz.call"
LAST_TURN = "awaaz.turn"  # participant attribute holding the latest turn

# (VAD silence, end-of-turn wait) per kind of answer expected (live_call.expects), in seconds.
# The VAD's silence ends the speech and asks the speech-to-text for its final words; LiveKit then waits
# until min_delay after the last speech before ending the turn. So a turn ends at the later of the two,
# and never before the final words. Measured with spoken Hindi answers (14 Dec 2026, Sarvam):
#   0.5 s silence: final words 0.77-0.86 s after the person stopped (7 turns), so the turn ends there.
#   0.3 s silence: final words 0.77-1.73 s (4 turns): Sarvam seems to wait for its own end of speech
#   when asked too early, so a shorter silence made short answers slower, not faster.
# So "short" waits like "normal" with Sarvam; lower it only for a speech-to-text measured to finish faster
# (docker logs awaaz-agent-1 2>&1 | python -m app.tools.call_timings shows each kind separately).
PAUSES = {
    "short": (0.5, 0.5),   # "three", "yes", "science"
    "normal": (0.5, 0.5),  # the read-back, dates, the ask call
    "long": (0.5, 1.2),    # the opening question, free text: a pause of up to 1.2 s does not end the answer
}
INTERRUPT_AFTER = 0.3  # seconds of speech over Awaaz before it pauses (VAD calls; LiveKit's default is 0.5)
DEEPGRAM_ENDPOINTING_MS = 300  # Deepgram's own end-of-speech silence, when it decides turns (Hindi, English)
SPEECH_STRIP = str.maketrans({c: " " for c in "\u201c\u201d\"*\n"})  # apostrophes stay


def speakable(text: str) -> str:
    """Text for the voice: no quote marks, asterisks or line breaks. The live voice speaks a sentence at a
    time, and Sarvam refuses a piece with no letters in it (a closing quote after a question mark)."""
    return " ".join(text.translate(SPEECH_STRIP).split())


def _one_stt(provider: str, lang: str, s: Settings, any_language: bool):
    if provider == "sarvam":  # with any_language, Sarvam works out which of the languages it hears
        return sarvam.STT(language="unknown" if any_language else bcp47(lang), model=s.sarvam_stt_model,
                          api_key=s.sarvam_api_key)
    return deepgram.STT(model=s.deepgram_model, language=lang, api_key=s.deepgram_api_key, smart_format=True,
                        endpointing_ms=DEEPGRAM_ENDPOINTING_MS)


def _one_tts(provider: str, lang: str, s: Settings):
    if provider == "sarvam":
        return sarvam.TTS(target_language_code=bcp47(lang), model=s.sarvam_tts_model, speaker=s.sarvam_tts_speaker or None,
                          api_key=s.sarvam_api_key)
    return elevenlabs.TTS(voice_id=s.elevenlabs_voice(lang), model=s.elevenlabs_model, api_key=s.elevenlabs_api_key,
                          language=lang)


def make_stt(lang: str, s: Settings, any_language: bool = False):
    """The call's ears: the first provider in Settings.live_stt_chain, with the rest as backups.

    With any_language, a question or answer can be in English, Hindi, Kannada or Telugu whatever the
    person's profile says. None when no streaming speech-to-text is set up (a text-only call)."""
    chain = [_one_stt(p, lang, s, any_language) for p in s.live_stt_chain(lang, any_language)]
    if len(chain) < 2:
        return chain[0] if chain else None
    # Give up on a provider after one failed try and move on; it is checked again in the background.
    return lk_stt.FallbackAdapter(chain, attempt_timeout=5.0, max_retry_per_stt=0, retry_interval=2.0)


def make_tts(lang: str, s: Settings):
    """The voice for a language: the first provider in Settings.live_tts_chain, with the rest as backups."""
    chain = [_one_tts(p, lang, s) for p in s.live_tts_chain(lang)]
    if len(chain) < 2:
        return chain[0] if chain else None
    return lk_tts.FallbackAdapter(chain, max_retry_per_tts=1)


def provider_name(svc) -> str:
    """"sarvam", "deepgram" or "elevenlabs", for logs. A fallback chain lists all of them, first choice first."""
    inner = getattr(svc, "_stt_instances", None) or getattr(svc, "_tts_instances", None)
    if inner:
        return ">".join(provider_name(i) for i in inner)
    svc = getattr(svc, "_stt", svc)  # a StreamAdapter around a provider
    return type(svc).__module__.removeprefix("livekit.plugins.").split(".")[0]


def watch_fallback(svc, what: str) -> None:
    """Log when a provider in a fallback chain stops answering, and when it is back."""
    if not hasattr(svc, "_stt_instances") and not hasattr(svc, "_tts_instances"):
        return

    def changed(ev) -> None:
        name = provider_name(getattr(ev, "stt", None) or getattr(ev, "tts", None))
        if ev.available:
            log.info("%s provider back", what, extra={"provider": name})
        else:
            log.warning("%s provider failed, using the next one", what, extra={"provider": name})

    svc.on(f"{what}_availability_changed", changed)


def load_template(code: str) -> dict:
    with SessionLocal() as db:
        tpl = db.get(Template, code)
        if tpl is None:
            raise LookupError(code)
        return as_dict(tpl)


def answer_question(user_id: int, programme: str, question: str, lang: str | None = None) -> dict:
    """A spoken question, answered exactly as POST /ask answers a typed one (and audited the same way)."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None:
            raise PermissionError("This account no longer exists.")
        client = OpenRouterClient()
        result = ask.ask_question(db, user, programme, question, lambda m, sc: client.chat_json(m, sc), lang=lang)
        audit.record(db, user.id, "ask", "programme", programme, measure=result["plan"].get("measure", ""), ai=True,
                     voice=True)
        db.commit()
        return result


async def synthesize(tts, text: str) -> list[rtc.AudioFrame]:
    """One line as audio frames, made ahead so it plays without waiting for the speech service."""
    frames: list[rtc.AudioFrame] = []
    async with tts.synthesize(text) as stream:
        async for chunk in stream:
            frames.append(chunk.frame)
    return frames


async def play(frames: list[rtc.AudioFrame]) -> AsyncIterator[rtc.AudioFrame]:
    for f in frames:
        yield f


async def voiced(tts, text: str) -> AsyncIterator[rtc.AudioFrame]:
    """A line in another language's voice, played as it arrives."""
    async with tts.synthesize(text) as stream:
        async for chunk in stream:
            yield chunk.frame


class VoiceAgent(Agent):
    """What both calls share: one turn at a time, cached fixed lines, "Okay" on a slow turn, and nudges.

    A flow (CallFlow or AskFlow) decides every word; this class only times and plays them."""

    def __init__(self, flow, publish: Callable[[dict], Any], ack: str, instructions: str, speaks: str = "en",
                 voice_for: Callable[[str], Any] | None = None):
        super().__init__(instructions=instructions)
        self.flow = flow
        self.publish = publish
        self.ack = ack                                 # the "Okay." line in this call's language
        self.speaks = speaks                           # the session's own voice
        self.voice_for = voice_for                     # lang -> another voice (asking by voice answers in kind)
        self.voices: dict[str, Any] = {}
        self.cache: dict[str, list[rtc.AudioFrame]] = {}
        self.lock = asyncio.Lock()
        self.nudges = 0                                # check-ins since the person last spoke
        self.spoke = 0                                 # times the person started speaking (see answer)
        self.closing = False
        self.readback = None                           # the read-back being spoken, until the next turn
        self.readback_unsaid = False                   # ...or it was only shown on the screen
        self.heard_at: dict = {}                       # LiveKit's timing for the spoken turn being answered
        self.waiting_since: float | None = None        # when the person stopped talking, until Awaaz makes a sound
        self.listening = "normal"                      # the PAUSES in use: what the last question asked for

    async def on_enter(self) -> None:
        await self._speak(self.flow.opening())

    async def on_user_turn_completed(self, turn_ctx: ChatContext, new_message: ChatMessage) -> None:
        self.heard_at = dict(new_message.metrics or {})
        self.waiting_since = self.heard_at.get("stopped_speaking_at")
        await self.answer(new_message.text_content or "")
        raise StopResponse()  # the flow has already replied

    def _readback_cut_short(self) -> bool:
        """Did the person talk over the read-back? Then an "okay" may not be a yes to sending the report."""
        h, unsaid = self.readback, self.readback_unsaid
        self.readback, self.readback_unsaid = None, False
        return unsaid or (h is not None and (h.interrupted or not h.done()))

    async def answer(self, text: str, typed: bool = False) -> None:
        async with self.lock:  # one turn at a time, in order
            if self.closing:
                return
            self.nudges = 0
            spoke = self.spoke
            await self.publish({"type": "thinking", "heard": text})
            cut = {"cut_short": True} if self._readback_cut_short() and not typed else {}  # typing is never an accident
            started = time.perf_counter()
            work = asyncio.ensure_future(asyncio.to_thread(self.flow.turn, text, **cut))  # the AI call blocks; keep audio free
            done, _ = await asyncio.wait({work}, timeout=ACK_AFTER)
            ack, ack_lang = self.flow.ack(text) if hasattr(self.flow, "ack") else (self.ack, self.speaks)
            acked = not done and text.strip() and (speakable(ack) in self.cache or ack_lang != self.speaks)
            if acked:
                self._say(ack, interruptible=True, lang=ack_lang)  # a slow turn: "Okay." now, the answer when ready
            reply = await work
            self._log_turn(typed, time.perf_counter() - started, bool(acked), reply)
            # Talking while Awaaz works something out interrupts it too: the screen still updates, but the
            # stale reply is not spoken; the answer to what was just said comes next instead.
            await self._speak(reply, silent=self.spoke != spoke and not reply.ended)
            if reply.ended:
                await self._close()

    def _log_turn(self, typed: bool, think: float, acked: bool, reply) -> None:
        """One line per turn, so the time from "stopped talking" to "Awaaz answers" can be split up.

        eou_ms: end of speech -> turn decided (VAD silence, end-of-turn wait, last words arriving).
        transcript_ms: end of speech -> final words. think_ms: reading the turn; ai says whether the LLM read it.
        What the person waits through in all is logged as "first sound"."""
        heard, self.heard_at = ({} if typed else self.heard_at), {}

        def ms(key: str):
            return round(heard[key] * 1000) if heard.get(key) is not None else None

        log.info("turn timing", extra={
            "typed": typed, "think_ms": round(think * 1000), "acked": acked, "ok": getattr(reply, "ok", True),
            "ai": getattr(reply, "ai", None), "pause": self.listening,
            "eou_ms": ms("end_of_turn_delay"), "transcript_ms": ms("transcription_delay"),
        })

    def on_speaking(self) -> None:
        """Awaaz started a sound: log how long the person waited after they stopped talking."""
        since, self.waiting_since = self.waiting_since, None
        if since:
            log.info("first sound", extra={"wait_ms": round((time.time() - since) * 1000)})

    def on_metrics(self, m) -> None:
        if isinstance(m, TTSMetrics) and not m.cancelled:
            log.info("voice timing", extra={"ttfb_ms": round(m.ttfb * 1000), "chars": m.characters_count,
                                            "provider": m.label, "streamed": m.streamed})

    async def on_away(self) -> None:
        """Nobody has spoken for NUDGE_AFTER seconds: check in, or end the call."""
        if self.lock.locked() or self.closing:
            return
        async with self.lock:
            self.nudges += 1
            reply = self.flow.nudge(self.nudges)
            await self._speak(reply, wait=True)
            if reply.ended:
                await self._close()
            else:
                self.session.reset_away_timer()  # listen again, and check in again if it stays quiet

    async def time_up(self) -> None:
        async with self.lock:
            if self.closing:
                return
            await self._speak(self.flow.time_up())
            await self._close()

    async def make_cache(self, lines: list[str]) -> None:
        """Make the fixed lines into audio in the background; a line plays from here once it is ready."""
        tts = self.session.tts
        if tts is None:
            return
        for text in lines:
            try:
                self.cache[speakable(text)] = await synthesize(tts, speakable(text))
            except Exception:  # the line is then spoken fresh, as before
                log.warning("could not prepare the line %r", text, exc_info=True)

    def _voice(self, lang: str | None):
        """The voice for a reply in another language than the session's, made once per call."""
        if not lang or lang == self.speaks or self.voice_for is None:
            return None
        if lang not in self.voices:
            self.voices[lang] = self.voice_for(lang)
        return self.voices[lang]

    def _say(self, text: str, interruptible: bool, lang: str | None = None):
        text = speakable(text)
        if (voice := self._voice(lang)) is not None:
            return self.session.say(text, audio=voiced(voice, text), allow_interruptions=interruptible)
        frames = self.cache.get(text)
        if frames:
            return self.session.say(text, audio=play(frames), allow_interruptions=interruptible)
        return self.session.say(text, allow_interruptions=interruptible)

    def listen_for(self, kind: str) -> None:
        """Time the end of the next answer for what the question asks: short, normal or long (PAUSES)."""
        if kind not in PAUSES or kind == self.listening:
            return
        silence, wait = PAUSES[kind]
        if (vad := getattr(self.session, "vad", None)) is not None:
            vad.update_options(min_silence_duration=silence)  # the running stream follows
        if (update := getattr(self.session, "update_options", None)) is not None:
            update(endpointing_opts={"min_delay": wait})
        self.listening = kind

    async def _speak(self, reply, wait: bool = False, silent: bool = False) -> None:
        if not reply.ended:
            self.listen_for(getattr(reply, "expects", "normal"))
        await self.publish(reply.message())
        if self.session.tts is not None and reply.say and not silent:
            handle = self._say(reply.say, interruptible=not reply.ended, lang=getattr(reply, "lang", None))
            if getattr(reply, "readback", False):
                self.readback = handle
            if reply.ended or wait:
                await handle
        elif silent and getattr(reply, "readback", False):
            self.readback_unsaid = True

    async def _close(self) -> None:
        self.closing = True
        await self.publish({"type": "ended"})
        self.session.shutdown()


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load(min_silence_duration=PAUSES["normal"][0])


# One process waits ready (Silero loaded) for the next call; the default in production is ten,
# which is more memory than a small server has.
server = AgentServer(setup_fnc=prewarm, load_threshold=get_settings().agent_load_threshold, num_idle_processes=1,
                     initialize_process_timeout=30.0)


@server.rtc_session(agent_name=get_settings().livekit_agent_name)
async def entrypoint(ctx: JobContext) -> None:
    s = get_settings()
    job = json.loads(ctx.job.metadata or "{}")
    mode = job.get("mode", "report")
    lang = job.get("language", "en")
    speaks = ask_call.SPEAKS if mode == "ask" else lang

    # Open the speech connections while the call's data loads, before joining the room.
    # Both calls hear any of the four languages (Sarvam detects it), so a report call can switch mid-call.
    stt, tts = make_stt(lang, s, any_language=True), make_tts(speaks, s)
    for svc, what in ((stt, "stt"), (tts, "tts")):
        if svc is not None:
            svc.prewarm()
            watch_fallback(svc, what)

    sent = 0

    async def publish(message: dict) -> None:
        """Send a call update. Data packets can be lost while the browser is still joining, so the
        latest turn is also kept in the agent's attributes, which LiveKit syncs on join and reconnect."""
        nonlocal sent
        sent += 1
        body = json.dumps({**message, "n": sent}, ensure_ascii=False, default=str)
        try:
            if message["type"] in ("turn", "answer"):
                await ctx.room.local_participant.set_attributes({LAST_TURN: body})
            await ctx.room.local_participant.publish_data(body.encode(), reliable=True, topic=TOPIC)
        except Exception:  # the person may have hung up mid-turn
            log.debug("could not send call update", exc_info=True)

    if mode == "ask":
        user_id, programme = int(job["user_id"]), job["programme_code"]
        flow = AskFlow(lambda q, lang: answer_question(user_id, programme, q, lang))
        agent = VoiceAgent(flow, publish, ask_call.line("ack", speaks),
                           "Awaaz Ask call. Answers come from the dashboards, not an LLM.", speaks=speaks,
                           voice_for=lambda lang: make_tts(lang, s))  # answers come in the question's language
        cached = [ask_call.line(k, speaks) for k in ask_call.CACHED_LINES]
    else:
        template = await asyncio.to_thread(load_template, job["template_code"])
        flow = CallFlow(template, lang)
        agent = VoiceAgent(flow, publish, live_call.line("ack", lang),
                           "Awaaz report call. Replies come from the report template, not an LLM.", speaks=lang,
                           voice_for=lambda other: make_tts(other, s))  # after "can you talk in Telugu?"
        cached = [live_call.line(k, lang) for k in live_call.CACHED_LINES]

    await ctx.connect()

    async def on_text(sess: AgentSession, ev: room_io.TextInputEvent) -> None:
        # Typed answers (a noisy place, or a word the speech-to-text keeps missing) take the same path.
        sess.interrupt()
        await agent.answer(ev.text, typed=True)

    # Interruptions: Silero hears you over Awaaz, and after INTERRUPT_AFTER of speech Awaaz pauses; if no
    # words follow within 2 s (a cough) it carries on with its sentence (LiveKit's false-interruption resume,
    # as in Xpectrum's agents). Xpectrum's newest agent drops the VAD and lets Deepgram's first words
    # interrupt (turn_detection="stt"); measured here that took 1.1 s against 0.55 s for the VAD, and Sarvam
    # (Kannada, Telugu) sends no words until you stop, so Awaaz keeps the VAD for every language.
    turn_handling = {"endpointing": {"min_delay": PAUSES["normal"][1]}, "interruption": {"min_duration": INTERRUPT_AFTER}}
    if s.turn_detection != "model":
        turn_handling["turn_detection"] = "vad"  # silence, timed per question (PAUSES), in every language
    session = AgentSession(
        stt=stt, tts=tts, vad=ctx.proc.userdata["vad"] if stt else None,
        turn_handling=turn_handling,
        user_away_timeout=NUDGE_AFTER if stt else None,  # no check-ins when Awaaz cannot hear anyway
    )

    session.on("metrics_collected", lambda ev: agent.on_metrics(ev.metrics))
    session.on("agent_state_changed", lambda ev: agent.on_speaking() if ev.new_state == "speaking" else None)

    @session.on("user_state_changed")
    def _on_user_state(ev: UserStateChangedEvent) -> None:
        if ev.new_state == "away":
            asyncio.create_task(agent.on_away())
        elif ev.new_state == "speaking":
            agent.nudges = 0
            agent.spoke += 1

    await session.start(
        agent,
        room=ctx.room,
        record=False,  # no audio or transcript is kept by LiveKit; the report is saved by the person
        room_options=room_io.RoomOptions(
            audio_input=stt is not None,
            audio_output=tts is not None,
            text_input=room_io.TextInputOptions(text_input_cb=on_text),
            close_on_disconnect=True,
            delete_room_on_close=True,
        ),
    )
    log.info("call started: mode=%s lang=%s ears=%s voice=%s turns=%s", mode, lang,
             provider_name(stt) if stt else None, provider_name(tts) if tts else None, s.turn_detection)
    tasks = [asyncio.create_task(agent.make_cache(cached))]

    started = time.monotonic()
    limit = 60 * int(job.get("max_minutes") or s.call_max_minutes)

    async def watch_clock() -> None:
        await asyncio.sleep(max(0, limit - (time.monotonic() - started)))
        await agent.time_up()

    tasks.append(asyncio.create_task(watch_clock()))
    ctx.add_shutdown_callback(lambda: _cancel(tasks))


async def _cancel(tasks: list[asyncio.Task]) -> None:
    for t in tasks:
        t.cancel()


if __name__ == "__main__":
    cli.run_app(server)
