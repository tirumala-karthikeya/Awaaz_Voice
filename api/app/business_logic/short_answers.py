"""Short answers read without the LLM: a number, a yes or no, or one of a field's options.

In a call, most answers are "three", "yes" or "science", replies to the question Awaaz just
asked. Sending those to the LLM costs a round trip (1.5 to 3.5 s measured) for nothing. This
module reads them directly, and only when the whole answer is that one value: every other
word must be a filler ("I", "total", "sir") or a word from the question itself ("3 classrooms").

When in doubt it gives up and the LLM reads the turn, as before:
  - two numbers ("three, no four", "3 out of 4", "दो-तीन")
  - a correction or hedge ("not", "but", "maybe", "about")
  - any other word ("3, and the HM was absent")
  - free text, dates and multiple choice (those always go to the LLM)
Whatever comes back is still checked by flow_engine.evaluate (min, max, rules), like the LLM's answer.
"""
from __future__ import annotations

import re
from typing import Any

from app.business_logic.confirm import STOP, _nfc, _spoken

# -------------------------------------------------------------------------------- numbers

_DIGITS = str.maketrans("०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯౦౧౨౩౪౫౬౭౮౯", "0123456789" * 3)

_EN_UNITS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
             "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
             "ninth": 9, "tenth": 10}

# 0 to 20, the tens, and 100. Larger numbers said as words go to the LLM; speech-to-text
# usually writes them as digits anyway.
_WORDS: dict[str, int] = {
    **{w: i for i, w in enumerate(_EN_UNITS)}, **_EN_TENS, "hundred": 100, **_ORDINALS,
    # Hindi
    "शून्य": 0, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "छे": 6, "सात": 7,
    "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15,
    "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19, "बीस": 20, "तीस": 30, "चालीस": 40, "पचास": 50,
    "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90, "सौ": 100,
    # Kannada
    "ಸೊನ್ನೆ": 0, "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8,
    "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10, "ಹನ್ನೊಂದು": 11, "ಹನ್ನೆರಡು": 12, "ಹದಿಮೂರು": 13, "ಹದಿನಾಲ್ಕು": 14, "ಹದಿನೈದು": 15,
    "ಹದಿನಾರು": 16, "ಹದಿನೇಳು": 17, "ಹದಿನೆಂಟು": 18, "ಹತ್ತೊಂಬತ್ತು": 19, "ಇಪ್ಪತ್ತು": 20, "ಮೂವತ್ತು": 30,
    "ನಲವತ್ತು": 40, "ಐವತ್ತು": 50, "ಅರವತ್ತು": 60, "ಎಪ್ಪತ್ತು": 70, "ಎಂಬತ್ತು": 80, "ತೊಂಬತ್ತು": 90, "ನೂರು": 100,
    # Telugu
    "సున్నా": 0, "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8,
    "తొమ్మిది": 9, "పది": 10, "పదకొండు": 11, "పన్నెండు": 12, "పదమూడు": 13, "పద్నాలుగు": 14, "పదిహేను": 15,
    "పదహారు": 16, "పదిహేడు": 17, "పద్దెనిమిది": 18, "పందొమ్మిది": 19, "ఇరవై": 20, "ముప్పై": 30, "నలభై": 40,
    "యాభై": 50, "అరవై": 60, "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90, "వంద": 100,
}
_NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
_ORDINAL = re.compile(r"^(\d+)(?:st|nd|rd|th)$")

# ------------------------------------------------------------------------------ yes / no

# Stricter than confirm.YES: "okay" or "fine" is not an answer to "Was the lab equipment working?".
YES = frozenset(_nfc("yes yeah yep yup haan han ha avunu houdu हाँ हां ಹೌದು అవును").split())
NO = frozenset(_nfc("no nope nahi nahin illa ledu kaadu नहीं ना ಇಲ್ಲ లేదు కాదు").split())

# ------------------------------------------------------------------------------ the rest

# Words that can stand around a short answer without adding anything to it.
FILLER = frozenset(_nfc("""
    i i've ive we we've he she they it it's its there that was were is are did do does had have has a an the
    total totally in of just only um uh hmm so ok okay sir madam maam ma'am ji please answer class grade std standard
    मैंने मैं हमने हम थे थी था थीं हैं है हुई हुआ हुए जी कुल तो ने सिर्फ केवल बस सर मैडम कक्षा क्लास
    ನಾನು ನಾವು ಸರ್ ಮೇಡಂ ಒಟ್ಟು ಅಷ್ಟು ಅಂತ ತರಗತಿ ಕ್ಲಾಸ್
    నేను మేము సార్ మేడం మొత్తం అండి తరగతి క్లాస్
""").split())
# Hedges and corrections: a number next to one of these is not plain.
HEDGE = frozenset(_nfc("""
    about around approximately roughly nearly almost maybe perhaps more less over under than between
    लगभग करीब शायद ज़्यादा ज्यादा कम ಸುಮಾರು ಬಹುಶಃ ಹೆಚ್ಚು ಕಡಿಮೆ సుమారు బహుశా ఎక్కువ తక్కువ దాదాపు
""").split())
NOT_PLAIN = (STOP | HEDGE) - NO


def _number(token: str) -> int | float | None:
    token = token.translate(_DIGITS)
    if _NUMBER.match(token):
        return float(token) if "." in token else int(token)
    if m := _ORDINAL.match(token):
        return int(m.group(1))
    return _WORDS.get(token)


def _numbers(tokens: list[str]) -> tuple[list[float], list[str]]:
    """The numbers in the answer ("twenty five" and "twenty-five" are one), and the words that are not numbers."""
    values: list[float] = []
    rest: list[str] = []
    after_ten = False
    for tok in tokens:
        for part in filter(None, tok.split("-")):
            n = _number(part)
            if n is None:
                rest.append(part)
                after_ten = False
            elif after_ten and part in _EN_UNITS and 0 < n < 10:
                values[-1] += n
                after_ten = False
            else:
                values.append(n)
                after_ten = part in _EN_TENS
    return values, rest


def has_number(text: str) -> bool:
    """Any number in the text, in digits or as a word ("15", "पंद्रह", "ಹದಿನೈದು")."""
    return bool(_numbers(_spoken(text))[0])


def _similar(a: str, b: str) -> bool:
    """Same word, or the same stem (Indian languages add endings: ತರಗತಿಗಳು / ತರಗತಿಗಳನ್ನು)."""
    if a == b:
        return True
    shared = 0
    for x, y in zip(a, b):
        if x != y:
            break
        shared += 1
    return shared >= 4 and shared >= 0.6 * min(len(a), len(b))


def _question_words(fdef: dict) -> list[str]:
    words: list[str] = []
    for key in ("ask", "label"):
        texts = fdef.get(key) or {}
        for text in (texts.values() if isinstance(texts, dict) else [texts]):
            words += _spoken(str(text))
    return words


def _only_filler(rest: list[str], question: list[str], allowed: frozenset[str] = frozenset()) -> bool:
    for w in rest:
        if w in allowed:
            continue
        if w in NOT_PLAIN or any(c.isdigit() for c in w):
            return False
        if w not in FILLER and not any(_similar(w, q) for q in question):
            return False
    return True


def _as_number(option: Any) -> float | None:
    try:
        return float(option)
    except (TypeError, ValueError):
        return None


def _choice(fdef: dict, tokens: list[str], question: list[str]) -> Any:
    """The one option the answer names, by its value ("6") or its label in any language."""
    values, rest = _numbers(tokens)
    if len(values) == 1:  # grades 6, 7, 8: "7", "class 7", "7th"
        hits = [o for o in fdef.get("options", []) if _as_number(o) == values[0]]
        return hits[0] if len(hits) == 1 and _only_filler(rest, question) else None
    if values:
        return None
    hits = []
    for opt in fdef.get("options", []):
        labels = [str(opt).replace("_", " ")]
        labels += list(((fdef.get("option_labels") or {}).get(str(opt)) or {}).values())
        for label in labels:
            words = _spoken(label)
            if words and all(w in tokens for w in words):
                left = [w for w in tokens if w not in words]
                if _only_filler(left, question):
                    hits.append(opt)
                    break
    return hits[0] if len(hits) == 1 else None


def read(template: dict, asked: str | None, text: str) -> dict | None:
    """{asked: value} when the whole answer is one plain value for the field just asked, else None."""
    if not asked:
        return None
    fdef = next((f for f in template["fields"] if f["key"] == asked), None)
    if fdef is None:
        return None
    tokens = _spoken(text)
    if not tokens or len(tokens) > 8:
        return None
    question = _question_words(fdef)
    ftype = fdef["type"]

    if ftype in ("integer", "number"):
        values, rest = _numbers(tokens)
        if len(values) == 1 and _only_filler(rest, question):
            return {asked: values[0]}
        return None

    if ftype == "boolean":
        said = {w in YES for w in tokens if w in YES or w in NO}
        rest = [w for w in tokens if w not in YES and w not in NO]
        if len(said) == 1 and _only_filler(rest, question) and not _numbers(tokens)[0]:
            return {asked: said.pop()}
        return None

    if ftype == "choice":
        value = _choice(fdef, tokens, question)
        return {asked: value} if value is not None else None

    return None  # text, dates, months, multiple choice, photos: the LLM reads those
