"""Ask your data: a question in plain words -> one figure, ranking, trend or list from the dashboards.

The AI never sees any data. It gets the question and the names of the measures this
person's dashboards offer (no values), and picks one, with a period and an area. The
answer is then computed by the dashboard code, inside the person's own area, and
written from fixed sentences (translated into the question's language when it is Hindi, Kannada or
Telugu, keeping exactly the same figures). An answer can only be wrong by answering a different
question, so every answer says which measure, period and area it used, and links to
the dashboard tab it came from.

Suggested questions carry their plan with them, so they work without an AI key.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.business_logic import dashboard
from app.business_logic.extraction import mask_phones
from app.business_logic.languages import script_language as question_language
from app.business_logic.scoping import GeoFilter, scoped_schools, user_programmes
from app.models import GeoUnit, User

MAX_QUESTION = 300
PERIODS = {"30d": "the last 30 days", "90d": "the last 90 days", "month": "this month", "last_month": "last month"}
ORDERS = ("lowest", "highest", "none")
SHORT_PERIODS = ("30d", "month", "last_month")  # too short for a month-by-month chart


def period_range(key: str, today: date | None = None) -> tuple[date, date]:
    """Same periods as the dashboard filter, plus last month (for summaries)."""
    today = today or date.today()
    if key == "month":
        return today.replace(day=1), today
    if key == "last_month":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end
    return today - timedelta(days=29 if key == "30d" else 89), today


# ---------------------------------------------------------------- what can be asked


@dataclass
class Measure:
    id: str          # card:<view>:<key> | column:<view>:<key> | chart:<view>:<key> | follow:<view>
    kind: str        # figure | ranking | trend | list
    view: str
    view_name: str
    label: str
    hint: str = ""   # for the AI only: what an ambiguous label means. People see the label.

    def line(self) -> str:
        what = {"figure": "one figure", "ranking": "compare areas", "trend": "change by month", "list": "named schools"}[self.kind]
        return f"{self.id} | {self.view_name}: {self.label}{f' ({self.hint})' if self.hint else ''} ({what})"


_CACHE: dict[tuple, tuple[float, list[Measure]]] = {}
CACHE_SECONDS = 600


def catalogue(db: Session, user: User, programme: str, today: date | None = None) -> list[Measure]:
    """Every measure this person's dashboards show for one programme (names only, no values)."""
    key = (user.id, programme)
    hit = _CACHE.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    start, end = period_range("30d", today)
    out: list[Measure] = []
    for code, name in _views(db, user, programme):
        d = dashboard.build(db, user, programme, code, start, end)
        for c in d["cards"]:
            out.append(Measure(f"card:{code}:{c['key']}", "figure", code, name, c["label"]))
        table = d["table"] or {}
        if table.get("level") in ("block", "cluster", "school", "district"):
            for col in table["columns"][1:]:
                if col["key"] not in ("status", "last", "state"):
                    hint = COLUMN_HINTS.get((code, col["key"])) or COLUMN_HINTS.get(("*", col["key"]))
                    out.append(Measure(f"column:{code}:{col['key']}", "ranking", code, name, f"{col['label']} by area", hint or ""))
        for ch in d["charts"]:
            out.append(Measure(f"chart:{code}:{ch['key']}", "trend", code, name, ch["title"]))
        if d["attention"]:
            hint = FOLLOW_HINTS.get(code)
            out.append(Measure(f"follow:{code}", "list", code, name, d["attention"]["title"], f"schools with {hint}" if hint else ""))
    _CACHE[key] = (time.monotonic(), out)
    return out


# What an area-table column means, where its short label alone could be read two ways. Keyed by
# (view, column); "*" applies to every view. Written here: the AI gets names, never values.
COLUMN_HINTS = {
    ("*", "visited"): "visit coverage: share of schools visited in the last 30 days",
    ("overview", "visits"): "visit coverage: share of schools visited in the last 30 days",
    ("*", "visits"): "number of visits in the period",
    ("*", "score"): "average classroom observation score, 1 to 4",
    ("assessments", "score"): "average assessment score, percent",
    ("*", "running"): "share of schools with a PBL session in the last 3 weeks",
    ("*", "took_part"): "students present as a share of enrolled",
    ("*", "overdue"): "schools past the agreed follow-up date with no visit since",
    ("*", "checked_in"): "share of schools that sent the monthly check-in",
    ("*", "attendance"): "average student attendance, percent",
    ("*", "learning"): "average student assessment score, percent",
    ("*", "practice"): "teacher practice score from classroom observations, 1 to 4",
    ("*", "active"): "share of labs with a session in the last 30 days",
    ("*", "broken"): "labs with an equipment problem",
    ("*", "below"): "share of students scoring below 40%",
    ("*", "missing"): "schools missing PBL materials",
    ("*", "progress"): "average project progress, percent of tasks done",
}

# What each follow-up list is about, in words, so the AI can match a question to it. Written here, not
# taken from the rows: the rows hold report text, and the AI never sees data.
FOLLOW_HINTS = {
    "indicators": "no monthly check-in, low attendance or a low assessment average",
    "cluster_visits": "no CRP visit in 30 days, a low observation score or an overdue follow-up",
    "stem_labs": "a lab equipment problem or no lab session in 30 days",
    "sessions": "no PBL session in the last 3 weeks, or a challenge at a session",
    "brp_visits": "no BRP visit in 30 days, a low observation score or missing materials",
    "assessments": "a low average score or many students below 40%",
    "mip": "an improvement project that is stuck, and why",
    "districts": "an improvement project that is stuck, and why",
}


def _views(db: Session, user: User, programme: str) -> list[tuple[str, str]]:
    if programme == dashboard.ALL:
        return [("overview", "All programmes")]
    prog = next((p for p in user_programmes(db, user) if p.code == programme), None)
    if prog is None:
        raise PermissionError(f"no access to programme {programme!r}")
    return [(v["code"], v["name"]) for v in prog.views]


def areas_in_scope(db: Session, user: User, programme: str) -> dict[str, tuple[str, str]]:
    """Block and cluster names this person can ask about -> (level, code)."""
    codes = None if programme == dashboard.ALL else [programme]
    names = {g.code: g.name for g in db.query(GeoUnit).all()}
    out: dict[str, tuple[str, str]] = {}
    for s in scoped_schools(db, user, codes):
        out.setdefault(names.get(s.block_code, s.block_code), ("block", s.block_code))
        out.setdefault(names.get(s.cluster_code, s.cluster_code), ("cluster", s.cluster_code))
    return out


def scope_name(db: Session, user: User, programme: str) -> str:
    """The name of this person's whole area when it is one cluster or one block, else ""."""
    codes = None if programme == dashboard.ALL else [programme]
    schools = scoped_schools(db, user, codes)
    for level in ("cluster_code", "block_code"):
        found = {getattr(s, level) for s in schools}
        if len(found) == 1 and len(schools) > 1:
            unit = db.get(GeoUnit, found.pop())
            return unit.name if unit else ""
    return ""


# ---------------------------------------------------------------- suggested questions (no AI needed)

SUGGESTIONS: dict[str, list[tuple[str, dict]]] = {
    "all": [
        ("How many reports came in by voice?", {"measure": "card:overview:common.voice_share"}),
        ("How many reports came in each month?", {"measure": "chart:overview:all.reports_by_month"}),
        ("How many AI-drafted reports are waiting for review?", {"measure": "card:overview:common.needs_review"}),
    ],
    "step": [
        ("Which blocks have the lowest CRP visit coverage?", {"measure": "column:cluster_visits:visited", "order": "lowest"}),
        ("How has student learning changed by month?", {"measure": "chart:indicators:step.learning_attendance"}),
        ("Which STEM labs need follow-up?", {"measure": "follow:stem_labs"}),
        ("How many CRP follow-ups are overdue?", {"measure": "card:cluster_visits:crp.overdue"}),
    ],
    "pbl": [
        ("Which blocks have the fewest schools running PBL?", {"measure": "column:sessions:running", "order": "lowest"}),
        ("What is the average PBL assessment score?", {"measure": "card:assessments:pbl.assessment_score"}),
        ("Is the classroom observation score improving?", {"measure": "chart:brp_visits:brp.score_by_month"}),
        ("Which schools need a BRP follow-up?", {"measure": "follow:brp_visits"}),
    ],
    "shikshagraha": [
        ("Which improvement projects are stuck?", {"measure": "follow:mip"}),
        ("Which blocks have the most schools with a project?", {"measure": "column:mip:with_project", "order": "highest"}),
        ("How is average project progress changing?", {"measure": "chart:mip:mip.progress_by_month"}),
    ],
    "missing_millions": [
        ("How many schools are in Missing Millions?", {"measure": "card:overview:common.schools"}),
    ],
}


def suggestions(db: Session, user: User, programme: str) -> list[dict]:
    ids = {m.id for m in catalogue(db, user, programme)}
    return [{"question": q, "plan": {"order": "none", "period": "90d", "area": "", **plan}}
            for q, plan in SUGGESTIONS.get(programme, []) if plan["measure"] in ids]


# ---------------------------------------------------------------- question -> plan (the only AI step)

SYSTEM = """You help people find figures on their school programme dashboards.
You get a question and a numbered list of measures (names only, no values). Pick the ONE
measure that answers the question, the order (lowest first, highest first, or none), the
period, and the area if the question names one. Use "none" as the measure when nothing in
the list answers it, for example a question about a single person, a student, or anything
the dashboards do not count. Set "about" to "data" when you pick a measure. With "none", set it to "help" only for a
greeting, thanks, or a question about what you can do; a question about a person, a teacher
or a student, or anything else, is "other". Never invent a measure, area or period that is not offered.
For a question about change over time ("each month", "improving", "trend"), pick a "change by
month" measure and the 90-day period unless the question names a longer one.
Match the shape of the question:
- "which blocks / clusters / districts", or highest / lowest across areas: a "compare areas" measure.
- "which schools", or schools that need something: a "named schools" list.
- "what is", "how many", or one number for the whole area: a "one figure" measure.
Only pick a measure when the person asks for a figure, a list or a comparison. A remark about the
conversation itself (which language they want to speak, "wait", "one minute", "okay", "hello", "thank you")
is "help" with measure "none", even when it contains a word that sounds like a measure (such as "waiting").
Questions may be in English, Hindi, Kannada or Telugu."""


def plan_schema(measures: list[Measure], areas: list[str]) -> dict:
    return {"type": "object", "additionalProperties": False,
            "required": ["measure", "order", "period", "area", "about"],
            "properties": {
                "measure": {"type": "string", "enum": [m.id for m in measures] + ["none"]},
                "order": {"type": "string", "enum": list(ORDERS)},
                "period": {"type": "string", "enum": list(PERIODS)},
                "area": {"type": "string", "enum": [""] + areas},
                "about": {"type": "string", "enum": ["data", "help", "other"]}}}


LLM = Callable[[list[dict], dict], dict]


def plan_question(question: str, measures: list[Measure], areas: list[str], llm: LLM, default_period: str = "90d") -> dict:
    listing = "\n".join(m.line() for m in measures)
    user = (f"Measures:\n{listing}\n\nAreas: {', '.join(areas) or '(only their own)'}\n"
            f"Periods: {', '.join(f'{k} = {v}' for k, v in PERIODS.items())}. "
            f"If the question names no period, use {default_period}.\n\nQuestion: {mask_phones(question)}")
    plan = llm([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}], plan_schema(measures, areas))
    return {"measure": plan.get("measure", "none"), "order": plan.get("order", "none"),
            "period": plan.get("period", default_period), "area": plan.get("area", ""),
            "about": plan.get("about", "data")}


# ---------------------------------------------------------------- answering in the question's language

LANG_NAMES = {"hi": "Hindi", "kn": "Kannada", "te": "Telugu"}
_FIGURES = re.compile(r"\d[\d,]*(?:\.\d+)?")
TRANSLATE = """Translate this answer from a school programme dashboard into {name}. It is shown to a
field worker and read aloud. Keep every number, percentage and year as Western digits (0-9), exactly
as written. Keep school, block, cluster and programme names as they are (you may write them in {name}
script). Translate only; add and leave out nothing."""


def _figures(text: str) -> list[str]:
    return sorted(f.replace(",", "") for f in _FIGURES.findall(text))


def translate(sentence: str, lang: str, llm: LLM) -> str | None:
    """The answer's sentence in the question's language, or None to keep the English.

    The AI only translates the finished sentence; a translation whose figures differ from the
    original (a dropped, changed or added number) is thrown away."""
    if lang not in LANG_NAMES or not sentence:
        return None
    out = llm([{"role": "system", "content": TRANSLATE.format(name=LANG_NAMES[lang])},
               {"role": "user", "content": sentence}],
              {"type": "object", "additionalProperties": False, "required": ["text"],
               "properties": {"text": {"type": "string"}}})
    text = " ".join(str(out.get("text", "")).split())
    if not text or _figures(text) != _figures(sentence) or question_language(text) != lang:
        return None
    return text


def ask_question(db: Session, user: User, programme: str, question: str, llm: LLM, default_period: str = "90d",
                 today: date | None = None, lang: str | None = None) -> dict:
    """A typed or spoken question -> its answer: the AI picks the plan, the dashboards answer it.

    Raises PermissionError outside the person's programmes, and the AI's errors
    (ProviderError, ProviderNotConfigured, ValueError) when it gives no plan."""
    measures = catalogue(db, user, programme, today)
    areas = sorted(areas_in_scope(db, user, programme))
    plan = plan_question(question, measures, areas, llm, default_period)
    result = answer(db, user, programme, plan, question, ai=True, today=today)
    lang = lang or question_language(question)  # `lang`: a language the person asked for on a voice call
    if lang != "en":  # answer in the language asked; the figures were checked to be the same
        try:
            said = translate(result["sentence"], lang, llm)
        except Exception:  # the English answer is still right
            said = None
        if said:
            result = {**result, "sentence": said, "sentence_en": result["sentence"], "language": lang}
    return result


# ---------------------------------------------------------------- plan -> answer (no AI)

_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _value(cell) -> float | None:
    """A table cell as a number for ranking: 78%, 2.5, 1,234, Yes/No."""
    if isinstance(cell, (int, float)):
        return float(cell)
    if cell in ("Yes", "No"):
        return 1.0 if cell == "Yes" else 0.0
    m = _NUM.search(str(cell or ""))
    return float(m.group().replace(",", "")) if m and str(cell) != "-" else None


def answer(db: Session, user: User, programme: str, plan: dict, question: str = "", ai: bool = False,
           today: date | None = None) -> dict:
    measures = {m.id: m for m in catalogue(db, user, programme, today)}
    m = measures.get(plan.get("measure", ""))
    period = plan.get("period") if plan.get("period") in PERIODS else "90d"
    widened = m is not None and m.kind == "trend" and period in SHORT_PERIODS
    if widened:
        period = "90d"  # a month-by-month chart over one month is a single point
    order = plan.get("order") if plan.get("order") in ORDERS else "none"
    start, end = period_range(period, today)
    base = {"question": question, "ai": ai, "plan": {**plan, "period": period, "order": order},
            "period": {"from": start.isoformat(), "to": end.isoformat(), "label": PERIODS[period]},
            "figure": None, "table": None, "chart": None, "follow_up": None, "link": None, "how": "",
            "language": "en"}
    if m is None:
        examples = [q for q, _ in SUGGESTIONS.get(programme, [])][:2]
        tries = f" For example: {' or '.join(f'“{q}”' for q in examples)}" if examples else ""
        if plan.get("about") == "help":
            return {**base, "kind": "none", "sentence": (
                "Hello. I answer questions about your programme from the dashboards, for the schools in your area: "
                "a figure, which blocks or clusters are highest or lowest, how something changed by month, "
                f"or which schools need follow-up.{tries}")}
        return {**base, "kind": "none", "sentence": (
            "The dashboards do not count that, so I cannot answer it from your data. I can give a figure, compare "
            f"areas, show a change by month, or list schools to follow up.{tries}")}

    area_name = plan.get("area") or ""
    area = areas_in_scope(db, user, programme).get(area_name)
    geo = GeoFilter(**{area[0]: area[1]}) if area else GeoFilter()
    if area and area[0] == "cluster":
        block = next((s.block_code for s in scoped_schools(db, user, None if programme == dashboard.ALL else [programme], geo)), None)
        geo.block = block
    where = area_name if area else "your area"  # an area outside theirs is ignored, and the answer says so
    d = dashboard.build(db, user, programme, m.view, start, end, geo)
    q = "?" + "&".join(f"{k}={v}" for k, v in (("block", geo.block), ("cluster", geo.cluster)) if v)
    link = f"/dashboard/{programme}/{m.view}{q if len(q) > 1 else ''}"
    how = f"{m.view_name}: {m.label}, {PERIODS[period]}, {where}" + (f", {order} first" if m.kind == "ranking" and order != "none" else "")
    if widened:
        how += " (widened to 90 days to show the change over months)"
    base.update({"kind": m.kind, "link": link, "how": how})

    if m.kind == "figure":
        key = m.id.split(":", 2)[2]
        c = next((c for c in d["cards"] if c["key"] == key), None)
        if c is None:
            return {**base, "kind": "none", "sentence": "There is no figure for that in this period and area."}
        sub = f" ({c['sub']})" if c["sub"] else ""
        return {**base, "figure": c, "sentence": f"{c['label']}: {c['display']}{sub}, in {where}, {PERIODS[period]}."}

    if m.kind == "ranking":
        key = m.id.split(":", 2)[2]
        table = d["table"] or {"rows": [], "columns": []}
        col = next((c for c in table["columns"] if c["key"] == key), None)
        rows = [r for r in table["rows"] if _value(r.get(key)) is not None]
        if col is None or not rows:
            return {**base, "kind": "none", "sentence": "There is nothing to compare for that in this period and area."}
        if order != "none":
            rows.sort(key=lambda r: _value(r[key]), reverse=order == "highest")
        cols = [table["columns"][0], col] + [c for c in table["columns"] if c["key"] == "status"]
        level = dashboard.LEVEL_LABEL.get(table.get("level", ""), "District").lower()
        shown = rows[:10]
        if order == "none":
            sentence = f"{col['label']} for each {level} in {where}, {PERIODS[period]}."
        else:
            first, rest = shown[0], shown[1:3]
            sentence = (f"{first['area']} is {order} on \u201c{col['label']}\u201d: {first[key]}."
                        + (f" Next: {', '.join(f'{r['area']} ({r[key]})' for r in rest)}." if rest else ""))
        return {**base, "sentence": sentence, "table": {"title": f"{col['label']} by {level}", "level": table.get("level"),
                                                        "columns": cols, "rows": shown}}

    if m.kind == "trend":
        key = m.id.split(":", 2)[2]
        ch = next((c for c in d["charts"] if c["key"] == key), None)
        if ch is None or not ch["x"]:
            return {**base, "kind": "none", "sentence": "There is no data for that chart in this period and area."}
        if ch["type"] == "line":
            unit = ch.get("unit", "")

            def v(x: float) -> str:
                return f"{round(x, 1):g}{unit}"
            parts = [f"{s['name']} went from {v(s['data'][0])} in {ch['x'][0]} to {v(s['data'][-1])} in {ch['x'][-1]}"
                     for s in ch["series"]] if len(ch["x"]) > 1 else [f"{s['name']}: {v(s['data'][0])} in {ch['x'][0]}" for s in ch["series"]]
            sentence = "; ".join(parts) + "."
        else:
            totals = [sum(s["data"][i] for s in ch["series"]) for i in range(len(ch["x"]))]
            top = max(range(len(totals)), key=totals.__getitem__)
            sentence = f"{ch['title']}: the most is {ch['x'][top]}, with {totals[top]:g}."
        return {**base, "sentence": sentence, "chart": ch}

    follow = d["attention"]
    if not follow or not follow["rows"]:
        return {**base, "kind": "none", "sentence": f"Nothing to follow up in {where}, {PERIODS[period]}."}
    first = follow["rows"][0]
    sentence = (f"{follow['total']:,} {'school' if follow['total'] == 1 else 'schools'} to follow up in {where}. "
                f"Most serious: {first['school']}, {first['reasons'][0][0].lower()}{first['reasons'][0][1:]}.")
    return {**base, "sentence": sentence, "follow_up": follow}
