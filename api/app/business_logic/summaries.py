"""AI-drafted programme summaries, written from the dashboard figures.

1. The figures: every tab of the programme is built for the chosen period and area
   (inside the person's own scope), and turned into short facts: the headline, the
   figures, which areas need support, how the charts moved, and the schools to
   follow up with their reasons.
2. The writing: with an AI key, the AI writes each section from those facts only.
   Any section whose text has a number that is not in its facts is replaced by the
   figures-only text, and says so. Without a key, every section is figures-only.
3. A person edits it and marks it checked. Nothing is sent anywhere from here.

The AI sees aggregate figures, school names and the short reasons field staff gave
(e.g. "Microscope lens broken"); never people's names, phone numbers or raw reports.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date

from sqlalchemy.orm import Session

from app.business_logic import dashboard
from app.business_logic.extraction import mask_phones
from app.business_logic.scoping import GeoFilter, user_programmes
from app.models import User

MAX_BODY = 4000


def _period_text(start: date, end: date) -> str:
    if start.year == end.year and start.month == end.month:
        return f"{start.day}–{end.day} {end:%b %Y}"
    return f"{start.day} {start:%b} to {end.day} {end:%b %Y}"


# ---------------------------------------------------------------- 1. the figures


def section_facts(d: dict) -> list[str]:
    facts: list[str] = []
    h = d["headline"]
    if h:
        facts.append(f"{h['figure']} {h['text']}" + (f" {h['note']}" if h["note"] else ""))
    for c in d["cards"]:
        if h and c["key"] == h["card_key"]:
            continue
        facts.append(f"{c['label']}: {c['display']}" + (f" ({c['sub']})" if c["sub"] else ""))
    table = d["table"] or {}
    rows = table.get("rows", [])
    level = dashboard.LEVEL_LABEL.get(table.get("level", ""), "")
    if level and any("status" in r for r in rows):
        for status in ("Needs support", "Watch"):
            names = [r["area"] for r in rows if r.get("status") == status]
            if names:
                more = f" and {len(names) - 8} more" if len(names) > 8 else ""
                facts.append(f"{level}s marked {status}: {', '.join(names[:8])}{more}")
        if rows and all(r.get("status") == "On track" for r in rows):
            facts.append(f"Every {level.lower()} is on track")
    for ch in d["charts"]:
        if ch["type"] == "line" and len(ch["x"]) > 1:
            unit = ch.get("unit", "")
            for s in ch["series"]:
                facts.append(f"{s['name']}: {s['data'][0]:g}{unit} in {ch['x'][0]}, {s['data'][-1]:g}{unit} in {ch['x'][-1]}")
        elif ch["type"] == "stacked" and len(ch["series"]) == 1 and ch["x"]:
            facts.append(f"{ch['title']} (times asked): " + ", ".join(f"{x} {v}" for x, v in list(zip(ch["x"], ch["series"][0]["data"]))[:4]))
    for a in d["alerts"]:
        facts.append(a["text"])
    follow = d["attention"]
    if follow and follow["rows"]:
        what = "lab" if follow["title"].startswith("Labs") else "school"
        facts.append(f"{follow['title']}: {follow['total']:,} {what}{'' if follow['total'] == 1 else 's'}")
        for r in follow["rows"][:3]:
            facts.append(f"{r['school']} ({r['place']}): {'; '.join(r['reasons'])}")
    return [mask_phones(f) for f in facts]


def gather(db: Session, user: User, programme_code: str, start: date, end: date, geo: GeoFilter) -> tuple[list[dict], bool]:
    """-> (sections with their facts, whether the figures come from sample data)."""
    prog = next((p for p in user_programmes(db, user) if p.code == programme_code), None)
    if prog is None:
        raise PermissionError(f"no access to programme {programme_code!r}")
    sections, sample, said = [], False, set()
    for v in prog.views:
        d = dashboard.build(db, user, programme_code, v["code"], start, end, geo)
        sample = sample or d["sample_data"]
        # A figure already given in an earlier section is not repeated (the overview and a tab share some).
        facts = [f for f in section_facts(d) if f not in said]
        said.update(facts)
        if facts:
            sections.append({"key": v["code"], "heading": "Summary" if v["kind"] == "overview" else v["name"], "facts": facts,
                             "link": f"/dashboard/{programme_code}/{v['code']}"})
    return sections, sample


# ---------------------------------------------------------------- 2a. writing from the figures (no AI)


def from_figures(facts: list[str]) -> str:
    """The headline as a sentence, then the rest as a list: plain, and every number traceable."""
    if not facts:
        return ""
    first = facts[0].rstrip(".") + "."
    rest = "\n".join(f"- {f.rstrip('.')}" for f in facts[1:])
    return first + ("\n\n" + rest if rest else "")


# ---------------------------------------------------------------- 2b. writing with the AI

SYSTEM = """You write a short summary of a school programme's dashboard for the programme team
at Mantra4Change, an Indian education nonprofit. You are given each section's facts.

Rules:
- Use only the facts given for that section. Every number you write must appear in its facts,
  written the same way (keep "72%", "2.6 of 4", "1,368"). Write numbers as digits.
- Keep each number with what it counts in the facts. If the facts say "Assessments recorded: 76",
  write "76 assessments", never "76 schools".
- Do not explain causes or add advice. Do not compare with anything not in the facts.
- Plain English, short sentences, active voice. 2 to 4 sentences per section.
- You may end a section with a short list of schools from that section's facts: each on its own
  line starting "- ", with the full school name and its reason. Only schools, never blocks or
  clusters, and never a school from another section.
- No headings, no bold, no mention of AI or of "facts"."""

LLM = Callable[[list[dict], dict], dict]
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
          "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"]
_WORD_NUM = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.IGNORECASE)
# Things the dashboards count. A number written next to one must be next to the same thing in the facts.
_COUNTED = ("school", "student", "lab", "session", "visit", "project", "block", "cluster", "district", "teacher",
            "classroom", "assessment", "follow-up", "update", "check-in", "report")
# A number (not part of a name like "A1" or "J2-03", nor the middle of "2,889"), then up to three words.
_PAIR = re.compile(r"(?<![\w,.-])(\d[\d,]*(?:\.\d+)?)%?(?:\s+of\s+\d[\d,]*)?((?:\s+[A-Za-z][\w-]*){1,3})")


def digits(text: str) -> str:
    """Spelled-out numbers up to twenty as digits, so "Four labs" is checked like "4 labs"."""
    return _WORD_NUM.sub(lambda m: str(_WORDS.index(m.group(1).lower())), text)


def numbers(text: str) -> set[str]:
    out = set()
    for n in _NUM.findall(digits(text)):
        n = n.replace(",", "")
        out.add(n[:-2] if n.endswith(".0") else n)
    return out


def misattributed(body: str, facts: list[str]) -> list[str]:
    """Numbers the AI put next to a counted thing ("76 schools") that the facts never pair with that thing.

    Catches a real figure given the wrong meaning, which the plain number check cannot see.
    """
    clauses = [c for f in facts for c in re.split(r"(?<=[.;])\s+|\s+\|\s+", digits(f).lower())]
    bad = []
    for n, after in _PAIR.findall(digits(body)):
        noun = next((w for w in _COUNTED if w in after.lower()), None)
        if noun is None:
            continue
        plain = n.replace(",", "")
        if not any(noun in c and plain in {x.replace(",", "") for x in _NUM.findall(c)} for c in clauses):
            bad.append(f"{n}{after}".strip())
    return bad


_INLINE_LIST = re.compile(r"(:)\s+-\s+")


_HEAD_AFTER_ITEM = re.compile(r"(?<=\.)\s+(?=[A-Z][^.:]*:\s*$)")


def tidy(body: str) -> str:
    """Puts each list item on a line of its own, with a blank line between text and a list.

    The AI sometimes runs a list into one line ("include: - A - B") or starts the next list
    on the last item's line ("- A. Schools to follow up:").
    """
    lines: list[str] = []
    for raw in body.splitlines():
        for line in _HEAD_AFTER_ITEM.split(raw.strip()):
            if _INLINE_LIST.search(line) and not line.startswith("- "):
                head, _, rest = _INLINE_LIST.split(line, maxsplit=1)
                lines.append(head + ":")
                lines.extend(f"- {item.strip()}" for item in re.split(r"\s+-\s+", rest) if item.strip())
            else:
                lines.append(line)
    out: list[str] = []
    for line in lines:
        if out and line and out[-1] and line.startswith("- ") != out[-1].startswith("- "):
            out.append("")
        out.append(line)
    return "\n".join(out).strip()


def school_names(facts: list[str]) -> set[str]:
    names = set()
    for f in facts:
        if m := re.match(r"(.+?) \((?:Cluster|Block|District)\b", f):
            names.add(m.group(1).strip())
        if m := re.match(r"(?:Schools|Labs) marked [^:]+: (.+)", f):
            names.update(n.strip() for n in re.split(r",| and ", m.group(1)) if n.strip())
    return names


def unlisted(body: str, facts: list[str]) -> list[str]:
    """List items that do not start with a school named in the facts (a block listed as a school, say)."""
    names = school_names(facts)
    items = [line[2:] for line in body.splitlines() if line.startswith("- ")]
    return [i for i in items if not any(i.startswith(n) for n in names)]


def write_with_ai(sections: list[dict], context: str, llm: LLM) -> list[dict]:
    schema = {"type": "object", "additionalProperties": False, "required": ["sections"], "properties": {"sections": {
        "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["key", "body"],
                                   "properties": {"key": {"type": "string", "enum": [s["key"] for s in sections]},
                                                  "body": {"type": "string"}}}}}}
    def header(s: dict) -> str:
        # A section with no schools in its facts gets no list: the AI otherwise borrows one from elsewhere.
        return f"[{s['key']}] {s['heading']}" + ("" if school_names(s["facts"]) else " (no list in this section)")
    facts = "\n\n".join(header(s) + "\n" + "\n".join(f"* {f}" for f in s["facts"]) for s in sections)
    reply = llm([{"role": "system", "content": SYSTEM},
                 {"role": "user", "content": f"{context}\n\nWrite one body for each section key.\n\n{facts}"}], schema)
    bodies = {s.get("key"): str(s.get("body", "")).strip() for s in reply.get("sections", []) if isinstance(s, dict)}
    allowed_extra = numbers(context)
    out = []
    for s in sections:
        body = tidy(bodies.get(s["key"], ""))
        stray = numbers(body) - numbers(" ".join(s["facts"]) + " " + s["heading"]) - allowed_extra
        checks_out = not stray and not misattributed(body, s["facts"]) and not unlisted(body, s["facts"])
        if body and checks_out and len(body) <= MAX_BODY:
            out.append({**s, "body": body, "source": "ai", "note": ""})
        else:
            note = ("The AI text used a number or a school that is not in the figures, or gave a number a different "
                    "meaning, so this section is written from the figures."
                    if body else "The AI did not write this section, so it is written from the figures.")
            out.append({**s, "body": from_figures(s["facts"]), "source": "figures", "note": note})
    return out


def write(sections: list[dict], context: str, llm: LLM | None) -> tuple[list[dict], str]:
    """-> (sections with bodies, writer). The writer is "ai" if the AI wrote any section."""
    if llm is None:
        return [{**s, "body": from_figures(s["facts"]), "source": "figures", "note": ""} for s in sections], "figures"
    written = write_with_ai(sections, context, llm)
    return written, "ai" if any(s["source"] == "ai" for s in written) else "figures"


def title_for(programme_name: str, area_name: str, start: date, end: date) -> str:
    return f"{programme_name} summary, {area_name or 'all your schools'}, {_period_text(start, end)}"


def context_for(programme_name: str, area_name: str, start: date, end: date, sample: bool) -> str:
    return (f"Programme: {programme_name}. Area: {area_name or 'all schools this person covers'}. "
            f"Period: {_period_text(start, end)}." + (" The data is sample data for a demo." if sample else ""))


def to_markdown(title: str, sections: list[dict], footer: str) -> str:
    parts = [f"# {title}"] + [f"## {s['heading']}\n\n{s['body']}" for s in sections] + [f"---\n\n{footer}"]
    return "\n\n".join(parts) + "\n"
