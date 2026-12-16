"""Transcript -> template fields, using an LLM through OpenRouter.

Rules the model is given:
  * extract only what the speaker actually said; unknown -> null
  * never output personal names of students
  * numbers as digits, dates as YYYY-MM-DD (relative dates resolved against today)
  * a date only when a day is named ("15 January", "tomorrow"); "next month" is no date, and a date
    the AI fills from words with no number or day word in them is dropped (drop_unsaid_dates)
  * free text summed up in the report's language (Hindi, Kannada, Telugu or English)
Phone numbers are masked before the text leaves our server.
Whatever comes back is cleaned and validated by flow_engine, never trusted as-is.
"""
from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable
from datetime import date

from app.business_logic import flow_engine, short_answers
from app.services.openrouter import OpenRouterClient

PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
LANG_NAMES = {"en": "English", "hi": "Hindi", "kn": "Kannada", "te": "Telugu"}

_JSON_TYPES = {
    "text": {"type": ["string", "null"]},
    "photo": {"type": ["string", "null"]},
    "integer": {"type": ["integer", "null"]},
    "number": {"type": ["number", "null"]},
    "boolean": {"type": ["boolean", "null"]},
    "date": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
    "month": {"type": ["string", "null"], "description": "YYYY-MM"},
}


def mask_phones(text: str) -> str:
    return PHONE_RE.sub("[phone]", text)


def json_schema_for(template: dict) -> dict:
    props: dict = {}
    for f in template["fields"]:
        if f["type"] == "photo":
            continue
        if f["type"] == "choice":
            schema = {"type": ["string", "null"], "enum": [str(o) for o in f["options"]] + [None]}
        elif f["type"] == "multi_choice":
            schema = {"type": ["array", "null"], "items": {"type": "string", "enum": [str(o) for o in f["options"]]}}
        else:
            schema = dict(_JSON_TYPES[f["type"]])
        schema["description"] = (schema.get("description", "") + " " + flow_engine.t(f.get("label"), "en")).strip()
        props[f["key"]] = schema
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _field_lines(template: dict) -> list[str]:
    lines = []
    for f in template["fields"]:
        if f["type"] == "photo":
            continue
        line = f"- {f['key']} ({f['type']}): {flow_engine.t(f.get('label'), 'en')}"
        if f.get("options"):
            line += f"; one of {f['options']}"
        if "min" in f or "max" in f:
            line += f"; range {f.get('min', '')}-{f.get('max', '')}"
        if f.get("show_if"):
            c = f["show_if"]
            line += f"; only relevant when {c['field']} {c.get('op', '==')} {c['value']}"
        lines.append(line)
    return lines


SCRIPT_NAMES = {"hi": "Devanagari", "kn": "Kannada", "te": "Telugu"}


def _rules(language: str) -> str:
    """Free text is summed up in the report's language, so a Hindi call reads back Hindi, not English."""
    name = LANG_NAMES.get(language, language)
    script = f" (in {SCRIPT_NAMES[language]} script)" if language in SCRIPT_NAMES else ""
    keep = (" Keep English terms the person used (for example TLM, library, SDMC) and names of schools and places"
            " as they are." if language != "en" else "")
    return (
        "2. Numbers as digits. Dates as YYYY-MM-DD, only when the speaker names a specific day: a date"
        " ('15 January', '15/1') or a day word ('today', 'yesterday', 'tomorrow', 'next Monday'), resolved"
        " against today's date. A vague time ('next month', 'next week', 'soon', 'in a few days') is not a"
        " date: use null.\n"
        "3. For choice fields use exactly one of the listed option values.\n"
        f"4. Free-text fields: a short summary written in {name}{script}.{keep} Never include students' names.\n"
        "5. Values already known are given; change one only if the new input corrects it.\n"
    )


def asked_line(template: dict, asked: str | None, language: str) -> str:
    """What Awaaz just asked, so a bare "three" or "yes" fills that field (in a call, answers are short)."""
    fdef = next((f for f in template["fields"] if f["key"] == asked), None) if asked else None
    if fdef is None:
        return ""
    question = flow_engine.t(fdef.get("ask"), "en") or flow_engine.t(fdef.get("label"), "en")
    return (f"Awaaz just asked: \"{question}\" (field {asked}). If the transcript is a short reply that does not "
            "say which field it is about (a number, yes or no, one of the options), it answers this question.\n\n")


def build_messages(template: dict, transcript: str, language: str, known: dict | None = None,
                   today: date | None = None, asked: str | None = None) -> list[dict]:
    today = today or date.today()
    system = (
        "You turn a field report from an Indian school programme into structured data.\n"
        f"Report type: {template['name']}. Today is {today.isoformat()}.\n"
        f"The speaker talks in {LANG_NAMES.get(language, language)} and may mix in English words.\n"
        "Rules:\n"
        "1. Extract only what the speaker clearly said. If a field was not mentioned, use null. Never guess.\n"
        + _rules(language) + "Fields:\n" + "\n".join(_field_lines(template))
    )
    user = (f"Already known: {json.dumps(known or {}, ensure_ascii=False)}\n\n{asked_line(template, asked, language)}"
            f"Transcript:\n{mask_phones(transcript)}")
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_photo_messages(template: dict, image_b64: str, mime: str, language: str, known: dict | None = None,
                         today: date | None = None) -> list[dict]:
    """A photo of a filled paper sheet or register page. Children's names in the photo are never copied."""
    today = today or date.today()
    system = (
        "You read a photo of a paper report sheet or register from an Indian school programme and turn it into structured data.\n"
        f"Report type: {template['name']}. Today is {today.isoformat()}.\n"
        f"The writing may be in {LANG_NAMES.get(language, language)} or English.\n"
        "Rules:\n"
        "1. Extract only what is clearly written. If a field is not on the page or is unreadable, use null. Never guess.\n"
        + _rules(language)
        + "6. The page may list children by name. Never copy a name; count rows instead when a field asks for a number.\n"
        "Fields:\n" + "\n".join(_field_lines(template))
    )
    user = [
        {"type": "text", "text": f"Already known: {json.dumps(known or {}, ensure_ascii=False)}"},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
    ]
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


LLMCall = Callable[[list[dict], dict], dict]


# Words that name one day, in the four languages. Indian-language words are matched inside longer
# words too ("ನಾಳೆಗೆ" = for tomorrow), so a stray match only keeps the AI's date, as before.
DAY_WORDS_EN = frozenset(("today", "yesterday", "tomorrow", "tonight", "monday", "tuesday", "wednesday", "thursday",
                          "friday", "saturday", "sunday", "aaj", "kal", "parson", "parso"))
DAY_WORDS_IN = (
    "आज", "कल", "परसों", "सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "बृहस्पतिवार", "शुक्रवार", "शनिवार", "रविवार",
    "ಇಂದು", "ನಿನ್ನೆ", "ನಾಳೆ", "ನಾಡಿದ್ದು", "ಸೋಮವಾರ", "ಮಂಗಳವಾರ", "ಬುಧವಾರ", "ಗುರುವಾರ", "ಶುಕ್ರವಾರ", "ಶನಿವಾರ", "ಭಾನುವಾರ",
    "ಆದಿತ್ಯವಾರ", "ఈరోజు", "ఈ రోజు", "నేడు", "నిన్న", "రేపు", "ఎల్లుండి", "సోమవారం", "మంగళవారం", "బుధవారం",
    "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం",
)


def names_a_day(text: str) -> bool:
    """Does the text name a day: a number ("15 January", "पंद्रह तारीख") or a day word ("tomorrow", "ರೇಪು")?"""
    words = set(re.findall(r"[a-z]+", text.lower()))
    return short_answers.has_number(text) or bool(words & DAY_WORDS_EN) or any(w in text for w in DAY_WORDS_IN)


def drop_unsaid_dates(template: dict, raw: dict, transcript: str, known: dict | None) -> dict:
    """Leave out a date the AI filled or changed when the words name no day ("we'll come again next month").

    The AI is told not to turn vague times into dates; this makes sure, since a wrong date is easy to
    miss in a read-back. Dates already known stay as they are."""
    if names_a_day(transcript):
        return raw
    dates = {f["key"] for f in template["fields"] if f["type"] == "date"}
    return {k: (None if k in dates and v is not None and v != (known or {}).get(k) else v) for k, v in raw.items()}


def _merge(known: dict | None, raw: dict) -> dict:
    merged = dict(known or {})
    for key, value in raw.items():
        if value is not None and value != []:
            merged[key] = value
    return merged


def extract(template: dict, transcript: str, language: str = "en", known: dict | None = None,
            llm: LLMCall | None = None, today: date | None = None, asked: str | None = None) -> dict:
    """Returns raw extracted values merged over `known` (run flow_engine.evaluate next).

    `asked`: the field Awaaz just asked about (a call turn), so a short reply fills it. A plain
    number, yes/no or option for that field is read without the LLM (short_answers)."""
    if asked and (plain := short_answers.read(template, asked, transcript)) is not None:
        return _merge(known, plain)
    if llm is None:
        client = OpenRouterClient()
        llm = lambda messages, schema: client.chat_json(messages, schema)  # noqa: E731
    raw = llm(build_messages(template, transcript, language, known, today, asked), json_schema_for(template))
    return _merge(known, drop_unsaid_dates(template, raw, transcript, known))


def extract_from_image(template: dict, image: bytes, mime: str, language: str = "en", known: dict | None = None,
                       llm: LLMCall | None = None, today: date | None = None) -> dict:
    """Same as extract(), from a photo, using the vision model."""
    if llm is None:
        client = OpenRouterClient()
        llm = lambda messages, schema: client.chat_json(messages, schema, model=client.s.model_vision)  # noqa: E731
    b64 = base64.b64encode(image).decode()
    raw = llm(build_photo_messages(template, b64, mime, language, known, today), json_schema_for(template))
    return _merge(known, raw)
