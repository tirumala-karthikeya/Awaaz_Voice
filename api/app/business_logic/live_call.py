"""What Awaaz says next in a live call, without any LiveKit code.

The LiveKit worker (app.agent.call_agent) streams the audio both ways; every
finished turn comes here. Replies only ever come from the template: the opening,
the next missing question, the read-back, or one of the fixed lines below. No
free-form LLM text is spoken, so the call cannot drift off the report.

Nothing is saved here. The browser shows what was filled in; when the person says yes
to the read-back (Reply.send) or taps Send for review, it sends the report through
POST /submissions as that person, where it is checked again and marked for review.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.business_logic import extraction, flow_engine, short_answers
from app.business_logic.confirm import likely_yes, plain_yes
from app.business_logic.languages import script_language, wants_language
from app.services.errors import ProviderError, ProviderNotConfigured

log = logging.getLogger("awaaz.call")

MAX_TURNS = 40          # a full report takes 5 to 15; this stops a stuck loop
MAX_UTTERANCE = 4000    # same cap as the typed flow
NUDGE_AFTER = 10.0      # seconds of silence on both sides before Awaaz checks in (Xpectrum uses 10)
MAX_NUDGES = 2          # after this many unanswered check-ins the call ends
ACK_AFTER = 0.6         # if a turn takes longer than this to read, say "Okay" first so the line is not silent

# Drafts in Hindi, Kannada and Telugu: to be checked by native speakers with the rest of the templates.
LINES: dict[str, dict[str, str]] = {
    "again": {
        "en": "Sorry, I did not catch that. Please say it again.",
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाया। कृपया फिर से बोलिए।",
        "kn": "ಕ್ಷಮಿಸಿ, ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.",
        "te": "క్షమించండి, నాకు అర్థం కాలేదు. దయచేసి మళ్ళీ చెప్పండి.",
    },
    "busy": {
        "en": "I could not reach the AI service just now. Please give that answer again in a moment.",
        "hi": "अभी AI सेवा से जुड़ नहीं पाया। कृपया थोड़ी देर में वही जवाब फिर से बोलिए।",
        "kn": "ಈಗ AI ಸೇವೆಯನ್ನು ತಲುಪಲು ಆಗಲಿಲ್ಲ. ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಅದೇ ಉತ್ತರವನ್ನು ಮತ್ತೆ ಹೇಳಿ.",
        "te": "ఇప్పుడు AI సేవను చేరుకోలేకపోయాను. కాసేపటి తర్వాత అదే సమాధానం మళ్ళీ చెప్పండి.",
    },
    "finish": {
        "en": "If that is right, say yes and I will send it for review. Or tell me what to change.",
        "hi": "अगर यह सही है, तो हाँ बोलिए, मैं इसे समीक्षा के लिए भेज दूँगा। या बताइए क्या बदलना है।",
        "kn": "ಇದು ಸರಿಯಾಗಿದ್ದರೆ ಹೌದು ಎಂದು ಹೇಳಿ, ನಾನು ಪರಿಶೀಲನೆಗೆ ಕಳುಹಿಸುತ್ತೇನೆ. ಅಥವಾ ಏನು ಬದಲಾಯಿಸಬೇಕು ಎಂದು ಹೇಳಿ.",
        "te": "ఇది సరైనదైతే అవును అనండి, నేను సమీక్షకు పంపిస్తాను. లేదా ఏమి మార్చాలో చెప్పండి.",
    },
    # Said as the browser sends the report, after a yes to the read-back.
    "sending": {
        "en": "Okay, sending it for review.",
        "hi": "ठीक है, समीक्षा के लिए भेज रहा हूँ।",
        "kn": "ಸರಿ, ಪರಿಶೀಲನೆಗೆ ಕಳುಹಿಸುತ್ತಿದ್ದೇನೆ.",
        "te": "సరే, సమీక్షకు పంపిస్తున్నాను.",
    },
    # Said when nobody has spoken for NUDGE_AFTER seconds; the question follows it.
    "nudge_1": {
        "en": "Take your time.",
        "hi": "आराम से बताइए।",
        "kn": "ನಿಧಾನವಾಗಿ ಹೇಳಿ.",
        "te": "నెమ్మదిగా చెప్పండి.",
    },
    "nudge_2": {
        "en": "Are you still there?",
        "hi": "क्या आप अभी भी लाइन पर हैं?",
        "kn": "ನೀವು ಇನ್ನೂ ಇದ್ದೀರಾ?",
        "te": "మీరు ఇంకా ఉన్నారా?",
    },
    "quiet": {
        "en": "I cannot hear anyone, so I will end the call here. What I filled in is on your screen.",
        "hi": "मुझे कोई आवाज़ नहीं आ रही, इसलिए मैं कॉल यहीं खत्म कर रहा हूँ। मैंने जो भरा है वह आपकी स्क्रीन पर है।",
        "kn": "ನನಗೆ ಯಾರ ಧ್ವನಿಯೂ ಕೇಳಿಸುತ್ತಿಲ್ಲ, ಆದ್ದರಿಂದ ಕರೆಯನ್ನು ಇಲ್ಲಿಗೆ ಮುಗಿಸುತ್ತೇನೆ. ನಾನು ತುಂಬಿದ್ದು ನಿಮ್ಮ ಪರದೆಯ ಮೇಲಿದೆ.",
        "te": "నాకు ఎవరి మాటా వినిపించడం లేదు, కాబట్టి కాల్ ఇక్కడితో ముగిస్తున్నాను. నేను నింపినది మీ స్క్రీన్ మీద ఉంది.",
    },
    # A short acknowledgement while a slow turn is being read, so the line is never silent.
    "ack": {
        "en": "Okay.",
        "hi": "ठीक है।",
        "kn": "ಸರಿ.",
        "te": "సరే.",
    },
    # Said when Awaaz switches language, before the question again in that language.
    "switched": {
        "en": "Sure, let us continue in English.",
        "hi": "ठीक है, अब हिंदी में बात करते हैं।",
        "kn": "ಸರಿ, ಈಗ ಕನ್ನಡದಲ್ಲಿ ಮುಂದುವರಿಸೋಣ.",
        "te": "సరే, ఇప్పుడు తెలుగులో మాట్లాడుదాం.",
    },
    "time_up": {
        "en": "That is the end of this call. What I filled in is on your screen to check and send.",
        "hi": "यह कॉल यहीं खत्म होती है। मैंने जो भरा है वह आपकी स्क्रीन पर है, जाँचकर भेज दीजिए।",
        "kn": "ಈ ಕರೆ ಇಲ್ಲಿಗೆ ಮುಗಿಯಿತು. ನಾನು ತುಂಬಿದ್ದು ನಿಮ್ಮ ಪರದೆಯ ಮೇಲಿದೆ, ಪರಿಶೀಲಿಸಿ ಕಳುಹಿಸಿ.",
        "te": "ఈ కాల్ ఇక్కడితో ముగిసింది. నేను నింపినది మీ స్క్రీన్ మీద ఉంది, సరిచూసి పంపండి.",
    },
}


def line(key: str, lang: str) -> str:
    return flow_engine.t(LINES[key], lang)


# Fixed lines whose audio the call agent makes once at the start, so they play at once.
# (The first nudge repeats the question, so it is spoken fresh.)
CACHED_LINES = ("ack", "again", "nudge_2", "sending")


def nudge_line(count: int, lang: str, question: str) -> tuple[str, bool]:
    """What to say after `count` silences in a row, and whether the call ends after it.

    The first check-in repeats the question, the second asks if anyone is there,
    and the one after that closes the call."""
    if count > MAX_NUDGES:
        return line("quiet", lang), True
    if count == 1:
        return f"{line('nudge_1', lang)} {question}".strip(), False
    return line("nudge_2", lang), False


Extract = Callable[..., dict]

# How long Awaaz waits before taking someone's answer as finished depends on what it asked for
# (the agent turns these into silence timings, call_agent.PAUSES):
#   "short"  - a number, yes/no or one option: one or two words, so answer quickly
#   "normal" - the read-back (yes, or a correction), a date
#   "long"   - the opening question and free text: people stop to think mid-sentence
SHORT_ANSWERS = ("integer", "number", "boolean", "choice")
LONG_ANSWERS = ("text", "multi_choice")


def expects(template: dict, state: dict) -> str:
    """What kind of answer the question in `state` asks for: "short", "normal" or "long"."""
    if state.get("complete") or not state.get("next_field"):
        return "normal"
    ftype = next((f["type"] for f in template["fields"] if f["key"] == state["next_field"]), "")
    return "short" if ftype in SHORT_ANSWERS else "long" if ftype in LONG_ANSWERS else "normal"


@dataclass
class Reply:
    """One thing Awaaz says, and the report as it stands after the turn."""
    say: str
    state: dict[str, Any]
    heard: str = ""
    ok: bool = True          # False when the turn could not be read (nothing changed)
    ended: bool = False      # True when the call should close after saying this
    lang: str = ""           # the language `say` is in (the call can switch), so the voice for it
    readback: bool = False   # this reads the whole report back, so a yes to it can send the report
    send: bool = False       # the person said yes: the browser sends the report now
    ai: bool = False         # the LLM read this turn (False: no reading needed, or a short answer read directly)
    expects: str = "normal"  # the kind of answer the question in `say` asks for (see expects())

    def message(self) -> dict[str, Any]:
        """The data message the browser gets for this turn."""
        return {"type": "turn", "heard": self.heard, "say": self.say, "ok": self.ok, "ended": self.ended,
                "state": self.state, "lang": self.lang, "send": self.send}


@dataclass
class CallFlow:
    template: dict
    lang: str
    extract: Extract = extraction.extract
    max_turns: int = MAX_TURNS
    data: dict = field(default_factory=dict)
    heard: list[str] = field(default_factory=list)
    turns: int = 0
    _asked_ai: bool = field(default=False, init=False, repr=False)  # set per turn
    _expects: str = field(default="normal", init=False, repr=False)  # what the last question asked for

    def __post_init__(self) -> None:
        self.data = flow_engine.apply_defaults(self.template, self.data)

    def _state(self) -> flow_engine.FlowState:
        return flow_engine.evaluate(self.template, self.data, self.lang)

    @property
    def transcript(self) -> str:
        return "\n".join(self.heard)

    def opening(self) -> Reply:
        state = self._state().as_dict()
        opening = flow_engine.opening_question(self.template, self.lang)
        # "Tell me about your visit": an open question, answered at length.
        self._expects = "long" if opening else expects(self.template, state)
        return Reply(say=opening or state["next_question"], state=state, lang=self.lang, expects=self._expects)

    def time_up(self) -> Reply:
        return Reply(say=line("time_up", self.lang), state=self._state().as_dict(), ended=True, lang=self.lang)

    def nudge(self, count: int) -> Reply:
        """Nobody has spoken for a while: check in, or end the call (see nudge_line)."""
        state = self._state()
        question = line("finish", self.lang) if state.complete else state.next_question
        say, ended = nudge_line(count, self.lang, question)
        self._expects = expects(self.template, state.as_dict())  # a check-in asks the field's own question
        return Reply(say=say, state=state.as_dict(), ended=ended, lang=self.lang, expects=self._expects)

    def ack(self, utterance: str) -> tuple[str, str]:
        """The "Okay." for a slow turn, in the language the person is speaking."""
        spoken = script_language(utterance)
        lang = spoken if spoken != "en" else self.lang
        return line("ack", lang), lang

    def turn(self, utterance: str, cut_short: bool = False) -> Reply:
        """What the person just said -> what Awaaz says next. `cut_short`: they talked over the read-back
        (or it was never spoken), so an "okay" may not be a yes to it; ask once more before sending."""
        self._asked_ai = False
        reply = self._turn(utterance, cut_short)
        reply.lang = self.lang
        reply.ai = self._asked_ai
        # A turn that could not be read asks for the same answer again ("please say it again").
        self._expects = expects(self.template, reply.state) if reply.ok else self._expects
        reply.expects = self._expects
        return reply

    def _send(self, text: str, state: flow_engine.FlowState) -> Reply:
        return Reply(say=line("sending", self.lang), state=state.as_dict(), heard=text, send=True)

    def _turn(self, utterance: str, cut_short: bool) -> Reply:
        text = " ".join((utterance or "").split())[:MAX_UTTERANCE]
        before = self._state()
        if not text:
            return Reply(say=line("again", self.lang), state=before.as_dict(), ok=False)

        self.turns += 1
        self.heard.append(text)
        if self.turns > self.max_turns:
            return self.time_up()

        # "Can you talk in Telugu?": switch, and ask the same question again in that language.
        if wanted := wants_language(text):
            self.lang = wanted
            state = self._state()
            again = state.readback if state.complete else state.next_question
            return Reply(say=f"{line('switched', self.lang)} {again}", state=state.as_dict(), heard=text,
                         readback=state.complete)
        # Answering in Hindi, Kannada or Telugu: Awaaz follows into that language.
        if (spoken := script_language(text)) != "en" and spoken != self.lang:
            self.lang = spoken
            before = self._state()

        # A yes to the read-back: send it. Nothing for the AI to read.
        if before.complete and plain_yes(text):
            if cut_short:
                return Reply(say=line("finish", self.lang), state=before.as_dict(), heard=text)
            return self._send(text, before)

        try:
            asked = None if before.complete else before.next_field  # so a bare "three" answers it
            # "three", "yes", "science": a plain answer to the question just asked needs no LLM round trip.
            plain = short_answers.read(self.template, asked, text)
            if plain is not None:
                filled = {**self.data, **plain}
            else:
                self._asked_ai = True
                filled = self.extract(self.template, text, self.lang, known=self.data, asked=asked)
        except ProviderNotConfigured:
            log.error("live call turn with no LLM configured")
            return Reply(say=line("busy", self.lang), state=before.as_dict(), heard=text, ok=False)
        except (ProviderError, ValueError) as e:
            log.warning("live call turn could not be read: %s", e)
            return Reply(say=line("busy", self.lang), state=before.as_dict(), heard=text, ok=False)

        after = flow_engine.evaluate(self.template, filled, self.lang)
        changed = after.data != before.data or after.errors != before.errors
        self.data = after.data
        if before.complete and after.complete and not changed:
            if likely_yes(text) and not cut_short:
                return self._send(text, after)
            return Reply(say=line("finish", self.lang), state=after.as_dict(), heard=text)  # not the read-back again
        if after.complete:
            return Reply(say=after.readback, state=after.as_dict(), heard=text, readback=True)
        say = after.next_question
        return Reply(say=say, state=after.as_dict(), heard=text)
