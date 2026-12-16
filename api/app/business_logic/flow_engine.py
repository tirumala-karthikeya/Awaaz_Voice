"""The question flow, driven only by the template (no AI here).

Used by every door:
  * form       - validate what the user typed
  * voice note - after AI extraction, find what is still missing
  * AI call    - decide the next question, then read back before saving

Template field shape (see app/seed/templates/*.yaml):
  key, type, required, label{lang}, ask{lang}, options, min, max,
  default (today | this_month), show_if {field, op, value}
Template flow shape:
  opening{lang}, rules [{left, op, right, message{lang}}]
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

FIELD_TYPES = ("text", "integer", "number", "boolean", "date", "month", "choice", "multi_choice", "photo")

_TRUE = {"true", "yes", "y", "1", "haan", "ha", "han", "houdu", "hau", "ಹೌದು", "हाँ", "हां"}
_FALSE = {"false", "no", "n", "0", "nahi", "nahin", "illa", "ಇಲ್ಲ", "नहीं"}

# The languages Awaaz asks questions in. English is the interface language; Hindi, Kannada and
# Telugu are the field languages. Adding one: template text, the phrases below, live_call.LINES,
# speech routing (config.py) and the web's Lang type.
LANGS = ("en", "hi", "kn", "te")

_PHRASES = {
    "readback_intro": {
        "en": "Here is what I have recorded:",
        "hi": "मैंने यह दर्ज किया है:",
        "kn": "ನಾನು ದಾಖಲಿಸಿದ್ದು ಇಷ್ಟು:",
        "te": "నేను నమోదు చేసింది ఇది:",
    },
    "readback_confirm": {
        "en": "Shall I send this for review?",
        "hi": "क्या मैं इसे समीक्षा के लिए भेज दूँ?",
        "kn": "ಇದನ್ನು ಪರಿಶೀಲನೆಗೆ ಕಳುಹಿಸಲೇ?",
        "te": "దీన్ని సమీక్షకు పంపమంటారా?",
    },
    "yes": {"en": "yes", "hi": "हाँ", "kn": "ಹೌದು", "te": "అవును"},
    "no": {"en": "no", "hi": "नहीं", "kn": "ಇಲ್ಲ", "te": "కాదు"},
}


def t(texts: dict | str | None, lang: str) -> str:
    """Pick the user's language, fall back to English."""
    if texts is None:
        return ""
    if isinstance(texts, str):
        return texts
    return texts.get(lang) or texts.get("en") or next(iter(texts.values()), "")


@dataclass
class FlowState:
    data: dict[str, Any]
    errors: dict[str, str] = field(default_factory=dict)  # field key (or "_rules") -> message
    missing: list[str] = field(default_factory=list)  # required + active + empty
    optional_open: list[str] = field(default_factory=list)  # optional + active + empty
    next_field: str | None = None
    next_question: str = ""
    complete: bool = False
    readback: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "data": self.data,
            "errors": self.errors,
            "missing": self.missing,
            "optional_open": self.optional_open,
            "next_field": self.next_field,
            "next_question": self.next_question,
            "complete": self.complete,
            "readback": self.readback,
        }


# ---------------------------------------------------------------- coercion


class CoercionError(ValueError):
    pass


def _resolve_relative_date(value: str, today: date) -> str | None:
    v = value.strip().lower()
    if v in ("today", "aaj", "ಇಂದು", "आज"):
        return today.isoformat()
    if v in ("yesterday", "kal", "ನಿನ್ನೆ", "कल"):
        return (today - timedelta(days=1)).isoformat()
    return None


def coerce(fdef: dict, value: Any, today: date | None = None) -> Any:
    """Turn a raw value (typed, or extracted by the AI) into the field's type.

    Returns None for "empty". Raises CoercionError if the value is unusable.
    """
    today = today or date.today()
    if value is None or (isinstance(value, str) and not value.strip()) or value == []:
        return None
    ftype = fdef.get("type", "text")

    if ftype in ("text", "photo"):
        return str(value).strip()

    if ftype == "integer":
        if isinstance(value, bool):
            raise CoercionError("expected a whole number")
        try:
            f = float(str(value).replace(",", "").strip())
        except ValueError as e:
            raise CoercionError("expected a whole number") from e
        if f != int(f):
            raise CoercionError("expected a whole number")
        return int(f)

    if ftype == "number":
        if isinstance(value, bool):
            raise CoercionError("expected a number")
        try:
            return float(str(value).replace(",", "").replace("%", "").strip())
        except ValueError as e:
            raise CoercionError("expected a number") from e

    if ftype == "boolean":
        if isinstance(value, bool):
            return value
        v = str(value).strip().lower()
        if v in _TRUE:
            return True
        if v in _FALSE:
            return False
        raise CoercionError("expected yes or no")

    if ftype == "date":
        if isinstance(value, date):
            return value.isoformat()
        rel = _resolve_relative_date(str(value), today)
        if rel:
            return rel
        try:
            return date.fromisoformat(str(value).strip()[:10]).isoformat()
        except ValueError as e:
            raise CoercionError("expected a date (YYYY-MM-DD)") from e

    if ftype == "month":
        v = str(value).strip()
        if re.fullmatch(r"\d{4}-\d{2}", v) and 1 <= int(v[5:]) <= 12:
            return v
        try:
            return date.fromisoformat(v[:10]).strftime("%Y-%m")
        except ValueError as e:
            raise CoercionError("expected a month (YYYY-MM)") from e

    if ftype == "choice":
        return _match_option(fdef, value)

    if ftype == "multi_choice":
        items = value if isinstance(value, list) else [s for s in re.split(r"[,;]", str(value)) if s.strip()]
        out = []
        for item in items:
            opt = _match_option(fdef, item)
            if opt not in out:
                out.append(opt)
        if len(out) > 1 and "none" in out:
            out.remove("none")
        return out or None

    raise CoercionError(f"unknown field type {ftype!r}")


def _norm(v: Any) -> str:
    return str(v).strip().lower().replace(" ", "_").replace("-", "_")


def _match_option(fdef: dict, value: Any) -> Any:
    for opt in fdef.get("options", []):
        if _norm(opt) == _norm(value):
            return opt
    raise CoercionError(f"expected one of {fdef.get('options', [])}")


# ---------------------------------------------------------------- conditions


def _compare(left: Any, op: str, right: Any) -> bool:
    try:
        if op == "==":
            return left == right
        if op == "!=":
            return left != right
        if op == "in":
            return left in (right or [])
        if op == ">":
            return left > right
        if op == ">=":
            return left >= right
        if op == "<":
            return left < right
        if op == "<=":
            return left <= right
    except TypeError:
        return False
    raise ValueError(f"unknown operator {op!r}")


def is_active(fdef: dict, data: dict) -> bool:
    """A conditional field only counts once the field it depends on is answered."""
    cond = fdef.get("show_if")
    if not cond:
        return True
    current = data.get(cond["field"])
    if current is None:
        return False
    return _compare(current, cond.get("op", "=="), cond.get("value"))


# ---------------------------------------------------------------- the engine


def apply_defaults(template: dict, data: dict, today: date | None = None) -> dict:
    today = today or date.today()
    out = dict(data)
    for f in template["fields"]:
        if out.get(f["key"]) is None and f.get("default"):
            if f["default"] == "today":
                out[f["key"]] = today.isoformat()
            elif f["default"] == "this_month":
                out[f["key"]] = today.strftime("%Y-%m")
    return out


def evaluate(template: dict, raw: dict, lang: str = "en", today: date | None = None) -> FlowState:
    """Clean the data, validate it and work out the next question."""
    today = today or date.today()
    fields = template["fields"]
    errors: dict[str, str] = {}
    data: dict[str, Any] = {}

    # 1. coerce every known field; unknown keys are dropped
    for f in fields:
        if f["key"] not in raw:
            continue
        try:
            v = coerce(f, raw[f["key"]], today)
        except CoercionError as e:
            errors[f["key"]] = str(e)
            continue
        if v is None:
            continue
        if f["type"] in ("integer", "number"):
            if "min" in f and v < f["min"]:
                errors[f["key"]] = f"must be at least {f['min']}"
                continue
            if "max" in f and v > f["max"]:
                errors[f["key"]] = f"must be at most {f['max']}"
                continue
        data[f["key"]] = v

    # 2. drop answers to questions that no longer apply (e.g. materials_missing
    #    after the user corrects materials_available to "yes")
    data = {k: v for k, v in data.items() if is_active(_field(template, k), data)}

    # 3. cross-field rules, only when both sides are known
    for rule in template.get("flow", {}).get("rules", []):
        left, right = data.get(rule["left"]), data.get(rule["right"])
        if left is not None and right is not None and not _compare(left, rule["op"], right):
            errors[rule["left"]] = t(rule.get("message"), lang) or "invalid"

    state = FlowState(data=data, errors=errors)
    for f in fields:
        if not is_active(f, data) or f["key"] in data:
            continue
        (state.missing if f.get("required") else state.optional_open).append(f["key"])

    # 4. next question: fix errors first, then fill missing required fields
    target = next(iter(errors), None) or (state.missing[0] if state.missing else None)
    if target and target != "_rules":
        fdef = _field(template, target)
        state.next_field = target
        state.next_question = t(fdef.get("ask"), lang) or t(fdef.get("label"), lang)
    state.complete = not errors and not state.missing
    if state.complete:
        state.readback = readback(template, data, lang)
    return state


def readback(template: dict, data: dict, lang: str = "en") -> str:
    parts = []
    for f in template["fields"]:
        if f["key"] not in data or f["type"] == "photo":
            continue
        parts.append(f"{t(f.get('label'), lang)}: {display_value(f, data[f['key']], lang)}")
    return f"{t(_PHRASES['readback_intro'], lang)} " + "; ".join(parts) + f". {t(_PHRASES['readback_confirm'], lang)}"


def option_text(fdef: dict, value: Any, lang: str = "en") -> str:
    """The label people see for a choice value, in their language (option_labels in the template)."""
    label = (fdef.get("option_labels") or {}).get(str(value))
    return t(label, lang) if label else str(value).replace("_", " ")


def display_value(fdef: dict, value: Any, lang: str = "en") -> str:
    if fdef["type"] == "boolean":
        return t(_PHRASES["yes" if value else "no"], lang)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, list):
        return ", ".join(option_text(fdef, v, lang) for v in value)
    return option_text(fdef, value, lang) if fdef["type"] == "choice" else str(value)


def opening_question(template: dict, lang: str = "en") -> str:
    return t(template.get("flow", {}).get("opening"), lang)


def _field(template: dict, key: str) -> dict:
    for f in template["fields"]:
        if f["key"] == key:
            return f
    raise KeyError(key)
