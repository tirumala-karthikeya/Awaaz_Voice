"""Is this a yes to "Shall I send this for review?" No AI decides it: sending is the one step of a
call that other people see, so it only happens on plain words from the lists below.
"""
from __future__ import annotations

import re
import unicodedata

MAX_WORDS = 14


def _nfc(text: str) -> str:
    # Zero-width joiners differ between keyboards and speech-to-text; drop them so words match.
    return unicodedata.normalize("NFC", text).replace("‌", "").replace("‍", "")


def _words(text: str) -> frozenset[str]:
    return frozenset(_nfc(text).split())


YES = _words("""
    yes yeah yep yup yah ok okay sure certainly absolutely definitely right correct fine perfect haan ji theek avunu sare houdu sari
    हाँ हां हा जी ठीक सही बिल्कुल बिलकुल ओके यस अच्छा ಹೌದು ಸರಿ ಆಯ್ತು ಆಯಿತು ಖಂಡಿತ ಓಕೆ ಯಸ್ ಸರಿಯಾಗಿದೆ
    అవును సరే సరి సరైనదే ఓకే అలాగే కరెక్ట్ కరెక్టే తప్పకుండా యస్ ఎస్
""")
SEND = _words("""
    send save submit sent saved bhejo pampandi भेज भेजो भेजिए भेजें भेजिये सेव सबमिट
    ಕಳುಹಿಸಿ ಕಳಿಸಿ ಕಳಿಸು ಕಳುಹಿಸು ಕಳುಹಿಸಬಹುದು ಕಳಿಸಬಹುದು ಉಳಿಸಿ ಸೇವ್ పంపు పంపండి పంపించు పంపించండి పంపవచ్చు పంపొచ్చు సేవ్ సెండ్
""")
REVIEW = _words("review रिव्यू समीक्षा ರಿವ್ಯೂ ರಿವ್ಯೂಗೆ ಪರಿಶೀಲನೆಗೆ రివ్యూ రివ్యూకి సమీక్షకు")
# Words that can stand around a yes without changing it.
AROUND = _words("""
    it its it's it’s this that thats that's that’s is you can please now go ahead the report for all to me i think so thanks thank and do
    है हैं कर करो करें कीजिए दीजिए दें इसे यह ये सब के लिए में को कृपया धन्यवाद ಮಾಡಿ ಮಾಡು ಇದನ್ನು ಇದು ಇದೆ ದಯವಿಟ್ಟು ಎಲ್ಲಾ
    చేయండి చెయ్యండి చేయి చెయ్యి దీన్ని ఇది దయచేసి కోసం అంతా
""")
STOP = _words("""
    no not don't don’t dont cannot can't can’t never wait but change instead wrong later actually add also except cancel stop hold
    what when who why how which नहीं मत रुको रुकिए बदलो लेकिन ಬೇಡ ಇಲ್ಲ ನಿಲ್ಲಿ ಆದರೆ ಬದಲಾಯಿಸಿ వద్దు కాదు లేదు ఆగండి ఆగు కానీ మార్చండి
""")


def _spoken(text: str) -> list[str]:
    said = re.sub(r"(कर|भेज) दो(?=[\s।,.!?]|$)", r"\1", _nfc(text).lower())  # "send it": here दो is not "two"
    return [w for w in (re.sub(r"^[^\w]+|[.,!?;:।\"”')]+$", "", w) for w in re.split(r"[\s,]+", said)) if w]


def plain_yes(text: str) -> bool:
    """Nothing but a yes or "send it", so it needs no reading by the AI."""
    words = _spoken(text)
    return (0 < len(words) <= MAX_WORDS and any(w in YES or w in SEND for w in words)
            and all(w in YES or w in SEND or w in REVIEW or w in AROUND for w in words))


def likely_yes(text: str) -> bool:
    """A yes that also says to send, around a misheard word ("It's okay. You can separate for review.").
    Only trust it once the AI has found no correction in it."""
    words = _spoken(text)
    return (0 < len(words) <= MAX_WORDS and any(w in YES for w in words) and any(w in SEND or w in REVIEW for w in words)
            and not any(w in STOP or any(c.isdigit() for c in w) for w in words))


def confirms(text: str, changed: bool) -> bool:
    """For the tap-to-answer call: a yes to a read-back, given whether the AI found a change in it."""
    return plain_yes(text) or (not changed and likely_yes(text))
