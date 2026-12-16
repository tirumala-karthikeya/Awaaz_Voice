"""Check a live call setup without a microphone: join a call room like the browser does,
type answers, and print what the Awaaz agent says back.

    uv run python -m app.tools.call_smoke --template step_crp_visit --lang en \
        "I observed three classrooms" "The score was three" "No discussion this time"
    # the corner chat's voice call (mode "ask"), as a user with programme access:
    uv run python -m app.tools.call_smoke --ask step --user-id 3 "Which block has the most schools to follow up?"
    # then stay quiet for 35 s to hear the check-ins (nudges) and the call ending:
    uv run python -m app.tools.call_smoke --quiet 35
    # speak the answers instead of typing them (made with the configured voice, streamed as a microphone),
    # to time the end of each turn; run from the folder with .env so the speech keys load:
    uv run --project api python -m app.tools.call_smoke --speak --lang hi "तीन" "हाँ"
    # "||" in a spoken answer is a pause (PAUSE seconds), to check a pause mid-answer does not end the turn:
    uv run --project api python -m app.tools.call_smoke --speak --lang hi "पुस्तकालय शुरू करेंगे || अगले महीने फिर आएँगे"

Needs the agent extra (uv sync --extra agent), a running LiveKit server and agent worker,
and the LIVEKIT_* settings. Typed answers go to the configured LLM: use sample answers only.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import secrets
import sys
import time
import wave

from livekit import api as lk
from livekit import rtc

from app.core.config import get_settings

TOPIC = "awaaz.call"
RATE = 48_000
FRAME = RATE // 100  # 10 ms
PAUSE = 0.9          # seconds of silence for "||" in a spoken answer


class Mic:
    """A microphone that sends silence until it is given speech, like a person waiting to answer."""

    def __init__(self) -> None:
        self.source = rtc.AudioSource(RATE, 1, queue_size_ms=50)  # a small queue, so "speech ended" is accurate
        self.queue: list[rtc.AudioFrame] = []
        self.spoken = asyncio.Event()
        self.ended_at = 0.0
        self.task: asyncio.Task | None = None

    async def start(self, room: rtc.Room) -> None:
        track = rtc.LocalAudioTrack.create_audio_track("mic", self.source)
        await room.local_participant.publish_track(track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
        self.task = asyncio.create_task(self._feed())

    async def _feed(self) -> None:
        silence = rtc.AudioFrame.create(RATE, 1, FRAME)
        while True:
            if self.queue:
                await self.source.capture_frame(self.queue.pop(0))
                if not self.queue:
                    self.ended_at = time.monotonic()
                    self.spoken.set()
            else:
                await self.source.capture_frame(silence)

    async def say(self, text: str, lang: str) -> float:
        """Speak `text` ("||" is a pause); returns when the last of it has gone out (time.monotonic())."""
        parts = [p.strip() for p in text.split("||") if p.strip()]
        frames: list[rtc.AudioFrame] = []
        for i, part in enumerate(parts):
            if i:
                frames += [rtc.AudioFrame.create(RATE, 1, FRAME) for _ in range(int(PAUSE * 100))]
            frames += await self._frames(part, lang)
        self.queue = frames
        self.spoken.clear()
        await self.spoken.wait()
        return self.ended_at

    async def _frames(self, text: str, lang: str) -> list[rtc.AudioFrame]:
        from app.services import speech
        audio, mime = await asyncio.to_thread(speech.speak, text, lang)
        if "wav" not in mime:
            raise SystemExit(f"--speak needs a WAV voice for {lang} (got {mime}); route it to Sarvam (TTS_ROUTING).")
        with wave.open(io.BytesIO(audio)) as w:
            rate, channels, pcm = w.getframerate(), w.getnchannels(), w.readframes(w.getnframes())
        resampler = rtc.AudioResampler(rate, RATE, num_channels=channels)
        frames = resampler.push(bytearray(pcm)) + resampler.flush()
        # 10 ms frames, mono
        data = b"".join(bytes(f.data.cast("B")) if channels == 1 else _mono(f) for f in frames)
        step = FRAME * 2
        return [rtc.AudioFrame(data[i:i + step].ljust(step, b"\0"), RATE, 1, FRAME) for i in range(0, len(data), step)]


def _mono(f: rtc.AudioFrame) -> bytes:
    import array
    samples = array.array("h", bytes(f.data.cast("B")))
    return array.array("h", samples[::f.num_channels]).tobytes()


async def _listening(room: rtc.Room, timeout: float) -> None:
    """Wait until the agent has spoken its line and listens again, as a person would (then a short beat)."""
    def state() -> str | None:
        return next((p.attributes.get("lk.agent.state") for p in room.remote_participants.values()
                     if p.attributes.get("lk.agent.state")), None)

    end = time.monotonic() + timeout
    spoke_by = time.monotonic() + 4  # a line made in advance can be over before we look
    while time.monotonic() < min(end, spoke_by) and state() != "speaking":
        await asyncio.sleep(0.02)
    while time.monotonic() < end and state() != "listening":
        await asyncio.sleep(0.02)
    await asyncio.sleep(0.4)


async def run(template: str, lang: str, answers: list[str], timeout: float, ask: str = "", user_id: int = 0,
              quiet: float = 0, speak: bool = False) -> int:
    s = get_settings()
    if not s.livekit_ready:
        print("LIVEKIT_URL (or LIVEKIT_PUBLIC_URL), LIVEKIT_API_KEY and LIVEKIT_API_SECRET must be set.")
        return 2
    if ask:
        job = {"mode": "ask", "programme_code": ask, "language": lang, "user_id": user_id, "max_minutes": 3}
    else:
        job = {"mode": "report", "template_code": template, "programme_code": "", "school_id": 0, "language": lang,
               "user_id": 0, "max_minutes": 3}
    room_name = f"call-smoke-{secrets.token_hex(4)}"
    token = (lk.AccessToken(s.livekit_api_key, s.livekit_api_secret)
             .with_identity("call-smoke").with_name("Call smoke test")
             .with_grants(lk.VideoGrants(room_join=True, room=room_name, can_publish_data=True, can_publish_sources=["microphone"]))
             .with_room_config(lk.RoomConfiguration(empty_timeout=30, agents=[
                 lk.RoomAgentDispatch(agent_name=s.livekit_agent_name, metadata=json.dumps(job))]))
             .to_jwt())
    turns: asyncio.Queue[dict] = asyncio.Queue()
    room = rtc.Room()

    @room.on("data_received")
    def _(pkt: rtc.DataPacket) -> None:
        if pkt.topic == TOPIC:
            msg = json.loads(pkt.data)
            if msg["type"] in ("turn", "answer", "ended"):
                turns.put_nowait(msg)
            elif msg["type"] == "thinking":
                decided.append(time.monotonic())

    decided: list[float] = []
    await room.connect(s.livekit_url or s.livekit_public_url, token)
    mic = Mic() if speak else None
    if mic:
        await mic.start(room)
    try:
        first = await asyncio.wait_for(turns.get(), timeout)
        print(f"Awaaz: {first['say']}")
        for answer in answers:
            print(f"You:   {answer}" + ("   (spoken)" if mic else ""))
            if mic:
                await _listening(room, timeout)
                decided.clear()
                sent = await mic.say(answer, lang)
            else:
                sent = time.monotonic()
                await room.local_participant.send_text(answer, topic="lk.chat")
            reply = await asyncio.wait_for(turns.get(), timeout)
            took = f"{time.monotonic() - sent:.1f} s"
            if mic and decided:
                took = f"turn decided {decided[0] - sent:.2f} s after you stopped, reply at {took}"
            print(f"Awaaz: {reply['say']}   ({took})")
            if "state" in reply:
                print(f"       filled: {json.dumps(reply['state']['data'], ensure_ascii=False)}")
            elif reply.get("answer"):
                print(f"       answer: {reply['answer'].get('kind')} / {reply['answer'].get('plan', {}).get('measure')}")
        start = time.monotonic()
        while (left := quiet - (time.monotonic() - start)) > 0:  # say nothing: the agent should check in
            try:
                msg = await asyncio.wait_for(turns.get(), left)
            except TimeoutError:
                break
            if msg["type"] == "ended":
                print(f"       (call ended at {time.monotonic() - start:.0f} s)")
                break
            print(f"Awaaz: {msg['say']}   (after {time.monotonic() - start:.0f} s of quiet)")
        return 0
    except TimeoutError:
        print(f"No answer from the agent within {timeout:.0f} s. Is the worker running and registered?")
        return 1
    finally:
        if mic and mic.task:
            mic.task.cancel()
        await room.disconnect()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--template", default="step_crp_visit")
    p.add_argument("--lang", default="en", choices=["en", "hi", "kn", "te"])
    p.add_argument("--timeout", type=float, default=30)
    p.add_argument("--ask", default="", help="programme code: test the corner chat's voice call instead")
    p.add_argument("--user-id", type=int, default=0, help="for --ask: a user who can see that programme")
    p.add_argument("--quiet", type=float, default=0, help="seconds to stay silent after the answers (nudges)")
    p.add_argument("--speak", action="store_true", help="speak the answers (needs a WAV voice, e.g. Sarvam) to time turns")
    p.add_argument("answers", nargs="*")
    a = p.parse_args()
    sys.exit(asyncio.run(run(a.template, a.lang, a.answers, a.timeout, a.ask, a.user_id, a.quiet, a.speak)))


if __name__ == "__main__":
    main()
