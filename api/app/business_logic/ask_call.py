"""What Awaaz says when you ask by voice from the corner chat, without any LiveKit code.

The LiveKit worker (app.agent.call_agent, mode "ask") hears the question and brings it
here. The answer is exactly what typing it would give (ask.ask_question): the AI only
picks the measure, the dashboards compute the figure. Awaaz reads the answer's sentence
aloud; the table, list or chart appears in the chat, as for a typed question.

Awaaz answers in the language of the question (ask.ask_question translates the
answer's sentence, keeping the same figures), so each reply carries its language and
the agent speaks it with that language's voice. The call listens in any of the four.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.business_logic.ask import MAX_QUESTION, question_language
from app.business_logic.languages import wants_language
from app.business_logic.live_call import MAX_NUDGES
from app.services.errors import ProviderError, ProviderNotConfigured

log = logging.getLogger("awaaz.ask_call")

MAX_TURNS = 30   # questions in one call; plenty for a meeting, and stops a stuck loop
SPEAKS = "en"    # the call's first voice (the greeting); replies switch to the question's language

# Drafts in Hindi, Kannada and Telugu: to be checked by native speakers with the rest of the templates.
LINES: dict[str, dict[str, str]] = {
    "opening": {"en": "Hello. Ask me about your programme, in English, Hindi, Kannada or Telugu. For example, "
                      "which block has the most schools to follow up."},
    "again": {
        "en": "Sorry, I did not catch that. Please ask again.",
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाया। कृपया फिर से पूछिए।",
        "kn": "ಕ್ಷಮಿಸಿ, ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಕೇಳಿ.",
        "te": "క్షమించండి, నాకు అర్థం కాలేదు. దయచేసి మళ్ళీ అడగండి.",
    },
    "busy": {
        "en": "I could not reach the AI service just now. Please ask again in a moment.",
        "hi": "अभी AI सेवा से जुड़ नहीं पाया। कृपया थोड़ी देर में फिर से पूछिए।",
        "kn": "ಈಗ AI ಸೇವೆಯನ್ನು ತಲುಪಲು ಆಗಲಿಲ್ಲ. ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಮತ್ತೆ ಕೇಳಿ.",
        "te": "ఇప్పుడు AI సేవను చేరుకోలేకపోయాను. కాసేపటి తర్వాత మళ్ళీ అడగండి.",
    },
    "denied": {
        "en": "You cannot see that programme's dashboards.",
        "hi": "आप उस कार्यक्रम के डैशबोर्ड नहीं देख सकते।",
        "kn": "ಆ ಕಾರ್ಯಕ್ರಮದ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್‌ಗಳನ್ನು ನೀವು ನೋಡಲು ಸಾಧ್ಯವಿಲ್ಲ.",
        "te": "ఆ కార్యక్రమం డాష్‌బోర్డులను మీరు చూడలేరు.",
    },
    "on_screen": {
        "en": "The details are in the chat.",
        "hi": "पूरी जानकारी चैट में है।",
        "kn": "ವಿವರಗಳು ಚಾಟ್‌ನಲ್ಲಿವೆ.",
        "te": "వివరాలు చాట్‌లో ఉన్నాయి.",
    },
    "nudge_1": {
        "en": "I am still here. Ask me another question, or hang up when you are done.",
        "hi": "मैं यहीं हूँ। कोई और सवाल पूछिए, या काम हो जाए तो कॉल काट दीजिए।",
        "kn": "ನಾನು ಇಲ್ಲೇ ಇದ್ದೇನೆ. ಇನ್ನೊಂದು ಪ್ರಶ್ನೆ ಕೇಳಿ, ಅಥವಾ ಮುಗಿದಿದ್ದರೆ ಕರೆ ಮುಗಿಸಿ.",
        "te": "నేను ఇక్కడే ఉన్నాను. ఇంకో ప్రశ్న అడగండి, లేదా పని అయిపోతే కాల్ ముగించండి.",
    },
    "nudge_2": {
        "en": "Are you still there?",
        "hi": "क्या आप अभी भी लाइन पर हैं?",
        "kn": "ನೀವು ಇನ್ನೂ ಇದ್ದೀರಾ?",
        "te": "మీరు ఇంకా ఉన్నారా?",
    },
    "quiet": {
        "en": "I cannot hear anyone, so I will end the call here.",
        "hi": "मुझे कोई आवाज़ नहीं आ रही, इसलिए मैं कॉल यहीं खत्म कर रहा हूँ।",
        "kn": "ನನಗೆ ಯಾರ ಧ್ವನಿಯೂ ಕೇಳಿಸುತ್ತಿಲ್ಲ, ಆದ್ದರಿಂದ ಕರೆಯನ್ನು ಇಲ್ಲಿಗೆ ಮುಗಿಸುತ್ತೇನೆ.",
        "te": "నాకు ఎవరి మాటా వినిపించడం లేదు, కాబట్టి కాల్ ఇక్కడితో ముగిస్తున్నాను.",
    },
    "too_many": {
        "en": "That is the end of this call. Start a new one to ask more.",
        "hi": "यह कॉल यहीं खत्म होती है। और पूछने के लिए नई कॉल शुरू कीजिए।",
        "kn": "ಈ ಕರೆ ಇಲ್ಲಿಗೆ ಮುಗಿಯಿತು. ಇನ್ನಷ್ಟು ಕೇಳಲು ಹೊಸ ಕರೆ ಆರಂಭಿಸಿ.",
        "te": "ఈ కాల్ ఇక్కడితో ముగిసింది. ఇంకా అడగాలంటే కొత్త కాల్ మొదలుపెట్టండి.",
    },
    "ack": {"en": "Okay.", "hi": "ठीक है।", "kn": "ಸರಿ.", "te": "సరే."},
    "switched": {
        "en": "Sure, I will answer in English. Ask your question.",
        "hi": "ठीक है, मैं हिंदी में जवाब दूँगा। अपना सवाल पूछिए।",
        "kn": "ಸರಿ, ನಾನು ಕನ್ನಡದಲ್ಲಿ ಉತ್ತರಿಸುತ್ತೇನೆ. ನಿಮ್ಮ ಪ್ರಶ್ನೆ ಕೇಳಿ.",
        "te": "సరే, నేను తెలుగులో సమాధానం ఇస్తాను. మీ ప్రశ్న అడగండి.",
    },
}


def line(key: str, lang: str) -> str:
    return LINES[key].get(lang) or LINES[key]["en"]


# Fixed English lines whose audio the agent makes once at the start, so they play at once.
CACHED_LINES = ("ack", "again", "nudge_1", "nudge_2")

Ask = Callable[[str, str], dict]  # (question, language to answer in) -> answer, as POST /ask gives it


@dataclass
class AskReply:
    """One thing Awaaz says, with the answer the chat shows for it."""
    say: str
    answer: dict[str, Any] | None = None
    heard: str = ""
    ok: bool = True
    ended: bool = False
    lang: str = "en"         # the language `say` is in, so the voice for it

    def message(self) -> dict[str, Any]:
        """The data message the browser gets for this turn."""
        return {"type": "answer", "heard": self.heard, "say": self.say, "answer": self.answer, "ok": self.ok,
                "ended": self.ended, "lang": self.lang}


def spoken(answer: dict, lang: str = "en") -> str:
    """The answer's sentence, and a pointer to the chat when there is more than a sentence to see."""
    say = answer.get("sentence", "")
    if answer.get("table") or answer.get("follow_up") or answer.get("chart"):
        say = f"{say} {line('on_screen', lang)}"
    return say


@dataclass
class AskFlow:
    ask: Ask                    # (question, answer language) -> answer, as POST /ask gives it
    max_turns: int = MAX_TURNS
    turns: int = 0
    heard: list[str] = field(default_factory=list)
    lang: str = "en"            # the language of the last question: check-ins follow it
    chosen: str = ""            # a language the person asked for ("can you talk in Telugu?"): answers stay in it

    def _reply(self, key: str, **kw) -> AskReply:
        return AskReply(say=line(key, self.lang), lang=self.lang if self.lang in LINES[key] else "en", **kw)

    def opening(self) -> AskReply:
        return AskReply(say=line("opening", "en"))

    def time_up(self) -> AskReply:
        return self._reply("too_many", ended=True)

    def nudge(self, count: int) -> AskReply:
        if count > MAX_NUDGES:
            return self._reply("quiet", ended=True)
        return self._reply("nudge_1" if count == 1 else "nudge_2")

    def ack(self, utterance: str) -> tuple[str, str]:
        """The "Okay." for a slow turn, in the language being spoken."""
        lang = question_language(utterance)
        return line("ack", lang), lang

    def turn(self, utterance: str) -> AskReply:
        text = " ".join((utterance or "").split())[:MAX_QUESTION]
        if not text:
            return self._reply("again", ok=False)
        self.turns += 1
        if self.turns > self.max_turns:
            return self.time_up()
        if wanted := wants_language(text):
            self.chosen = self.lang = wanted
            return self._reply("switched", heard=text)
        asked_in = question_language(text)
        if asked_in != "en":
            self.chosen = ""  # asked in Hindi, Kannada or Telugu: answer in that
        self.lang = self.chosen or asked_in
        try:
            answer = self.ask(text, self.lang)
        except PermissionError:
            return self._reply("denied", heard=text, ok=False)
        except (ProviderError, ProviderNotConfigured, ValueError) as e:
            log.warning("spoken question could not be answered: %s", e)
            return self._reply("busy", heard=text, ok=False)
        lang = answer.get("language", "en")  # English when the translation was not used
        return AskReply(say=spoken(answer, lang), answer=answer, heard=text, lang=lang)
