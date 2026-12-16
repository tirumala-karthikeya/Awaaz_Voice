"""Which language someone is speaking, and whether they are asking Awaaz to switch. No AI involved.

Used by both voice calls: Awaaz follows the person into Hindi, Kannada or Telugu when they
start answering in it, and switches when they ask ("can you talk in Telugu?").
"""
from __future__ import annotations

import re

SCRIPTS = (("te", 0x0C00, 0x0C7F), ("kn", 0x0C80, 0x0CFF), ("hi", 0x0900, 0x097F))

# Each language's name as people say it, in all four languages and scripts.
NAMES = {
    "en": ("english", "इंग्लिश", "अंग्रेज़ी", "अंग्रेजी", "ಇಂಗ್ಲಿಷ್", "ఇంగ్లీష్", "ఇంగ్లిష్", "ఆంగ్ల"),
    "hi": ("hindi", "हिंदी", "हिन्दी", "ಹಿಂದಿ", "హిందీ"),
    "kn": ("kannada", "कन्नड़", "कन्नड", "ಕನ್ನಡ", "కన్నడ"),
    "te": ("telugu", "तेलुगु", "तेलगु", "ತೆಲುಗು", "తెలుగు"),
}
# Words that make it a request about the conversation, not an answer that names a language
# ("the class was in Kannada medium" does not switch).
ASKING = ("speak", "talk", "language", "reply", "answer in", "continue in", "switch",
          "बोल", "बात", "भाषा", "ಮಾತನಾಡ", "ಮಾತಾಡ", "ಭಾಷೆ", "ಹೇಳಿ", "మాట్లాడ", "భాష", "చెప్ప")
MAX_REQUEST_WORDS = 14
# So short that naming a language can only be a request ("in Telugu?", "Telugu please", "తెలుగులో"),
# even when the speech-to-text garbles the asking words ("Katak in Telugu?"). No report question
# takes a language as its answer.
SHORT_REQUEST_WORDS = 4


def script_language(text: str) -> str:
    """The language a text is written in, from its script: Telugu, Kannada, Hindi (Devanagari), else English."""
    counts = {lang: sum(lo <= ord(c) <= hi for c in text) for lang, lo, hi in SCRIPTS}
    lang, n = max(counts.items(), key=lambda kv: kv[1])
    return lang if n else "en"


def wants_language(text: str) -> str | None:
    """The language a short request asks Awaaz to speak ("can you talk in Telugu?"), else None."""
    said = " ".join(text.lower().split())
    words = len(said.split())
    if not said or words > MAX_REQUEST_WORDS:
        return None
    if words > SHORT_REQUEST_WORDS and not any(w in said for w in ASKING):
        return None
    named = [lang for lang, names in NAMES.items() if any(re.search(re.escape(n), said) for n in names)]
    return named[-1] if len(set(named)) == 1 else None
