"""Programme dashboards.

The programme's view config (programmes.yaml -> DB) lists which metric cards
and which table to show; this module implements those metric codes and the
shared pieces every tab uses: area tables (block -> cluster -> school), the
"schools to follow up" list and chart helpers. Each tab's own view (its
`builder` in programmes.yaml) lives in dashboard_views.py.

Phase 1 computes in Python over the filtered rows: fine for the demo size
(~800 schools, ~10k reports). Move heavy metrics to SQL / materialised views
when real volumes arrive.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.business_logic import flow_engine
from app.business_logic.scoping import GeoFilter, scoped_schools, user_programmes
from app.models import GeoUnit, Programme, School, Submission, Template, User

ALL = "all"


@dataclass
class Ctx:
    db: Session
    user: User
    programme: Programme | None  # None = All programmes
    programme_codes: list[str]
    schools: list[School]
    start: date
    end: date
    subs: list[Submission]
    templates: dict[str, Template]
    geo_names: dict[str, str]
    _cache: dict = field(default_factory=dict)

    @property
    def school_ids(self) -> set[int]:
        return {s.id for s in self.schools}

    def by(self, template_code: str) -> list[Submission]:
        key = ("by", template_code)
        if key not in self._cache:
            self._cache[key] = [s for s in self.subs if s.template_code == template_code]
        return self._cache[key]

    def within(self, subs: list[Submission], days: int) -> list[Submission]:
        cutoff = self.end - timedelta(days=days - 1)
        return [s for s in subs if s.report_date >= cutoff]

    def school(self, school_id: int) -> School | None:
        if "school_map" not in self._cache:
            self._cache["school_map"] = {s.id: s for s in self.schools}
        return self._cache["school_map"].get(school_id)

    def blocks(self) -> list[str]:
        return sorted({s.block_code for s in self.schools})


# ---------------------------------------------------------------- helpers


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _pct(n: int | float, d: int | float) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def _status(value: float, good: float, warn: float) -> str:
    return "good" if value >= good else "warn" if value >= warn else "bad"


def card(key: str, label: str, value: Any, display: str, sub: str = "", status: str = "neutral") -> dict:
    return {"key": key, "label": label, "value": value, "display": display, "sub": sub, "status": status}


def _avg(values: list[float]) -> float | None:
    return round(mean(values), 1) if values else None


def _latest_per(subs: list[Submission], key: Callable[[Submission], Any]) -> dict[Any, Submission]:
    out: dict[Any, Submission] = {}
    for s in sorted(subs, key=lambda x: (x.report_date, x.id)):
        out[key(s)] = s
    return out


def _schools_with(subs: list[Submission]) -> set[int]:
    return {s.school_id for s in subs}


def _share(n: int, d: int) -> str:
    """A share for a table cell; for a single school it reads as yes or no."""
    if d == 1:
        return "Yes" if n else "No"
    return f"{_pct(n, d):.0f}%" if d else "-"


def _pct_text(v: float | None) -> str:
    return f"{v:.0f}%" if v is not None else "-"


def _short(d: date | str) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return f"{d.day} {d:%b}"


# ---------------------------------------------------------------- areas: block -> cluster -> school

LEVEL_LABEL = {"block": "Block", "cluster": "Cluster", "school": "School"}


@dataclass
class Area:
    level: str
    code: str
    name: str
    schools: list[School]

    @property
    def ids(self) -> set[int]:
        return {s.id for s in self.schools}


def areas(ctx: Ctx) -> list[Area]:
    """Rows of an area table: blocks; clusters when only one block is in view; schools when only one cluster is.

    So a BRP (one block) starts at clusters and a CRP (one cluster) starts at schools, and
    choosing a block or cluster in the filters moves one level down.
    """
    if "areas" not in ctx._cache:
        out: list[Area] = []
        for level in ("block", "cluster"):
            groups: dict[str, list[School]] = defaultdict(list)
            for s in ctx.schools:
                groups[getattr(s, f"{level}_code")].append(s)
            if len(groups) > 1 or not ctx.schools:
                out = [Area(level, c, ctx.geo_names.get(c, c), ss) for c, ss in sorted(groups.items())]
                break
        else:
            out = [Area("school", s.imis_code, s.name, [s]) for s in sorted(ctx.schools, key=lambda s: s.imis_code)]
        ctx._cache["areas"] = out
    return ctx._cache["areas"]


def area_table(ctx: Ctx, title: str, columns: list[tuple[str, str]], row: Callable[[Area], dict | None]) -> dict:
    """A table with one row per area. `title` is used at block level; deeper levels say where they are."""
    items = areas(ctx)
    level = items[0].level if items else "block"
    if level == "cluster":
        title = f"Clusters in {ctx.geo_names.get(items[0].schools[0].block_code, 'this block')}"
    elif level == "school":
        title = f"Schools in {ctx.geo_names.get(items[0].schools[0].cluster_code, 'this cluster')}"
    rows = []
    for a in items:
        r = row(a)
        if r is not None:
            rows.append({"area": a.name, "area_code": a.code, "level": a.level, **r})
    cols = [{"key": "area", "label": LEVEL_LABEL[level]}]
    cols += [{"key": k, "label": label} for k, label in columns if not (level == "school" and k == "schools")]
    return {"title": title, "level": level, "columns": cols, "rows": rows}


# ---------------------------------------------------------------- schools to follow up

LEVEL_RANK = {"bad": 0, "warn": 1, "neutral": 2}
FollowUp = tuple[int, str, str, "Submission | None"]  # school id, level, reason, the report behind it


def follow_up(ctx: Ctx, items: list[FollowUp], title: str = "Schools to follow up", limit: int = 60) -> dict:
    """One row per school, the most serious first, each linked to the report that raised it."""
    rows: dict[int, dict] = {}
    for school_id, level, reason, sub in items:
        school = ctx.school(school_id)
        if school is None:
            continue
        row = rows.get(school_id)
        if row is None:
            rows[school_id] = {"school": school.name, "level": level, "reasons": [reason],
                               "place": f"{ctx.geo_names.get(school.cluster_code, '')}, {ctx.geo_names.get(school.block_code, '')}",
                               "report_id": sub.id if sub else None, "date": sub.report_date.isoformat() if sub else None}
            continue
        row["reasons"].append(reason)
        if LEVEL_RANK[level] < LEVEL_RANK[row["level"]]:
            row["level"] = level
            if sub:
                row["report_id"], row["date"] = sub.id, sub.report_date.isoformat()
        elif row["report_id"] is None and sub:
            row["report_id"], row["date"] = sub.id, sub.report_date.isoformat()
    ordered = sorted(rows.values(), key=lambda r: (LEVEL_RANK[r["level"]], r["school"]))
    return {"title": title, "total": len(ordered), "rows": ordered[:limit]}


# ---------------------------------------------------------------- charts

Agg = Callable[[list[Submission]], "float | None"]


def _month(s: Submission) -> str:
    return s.report_date.strftime("%Y-%m")


def _month_label(m: str) -> str:
    return date.fromisoformat(m + "-01").strftime("%b %Y")


def avg_of(key: str) -> Agg:
    return lambda subs: _avg([s.data[key] for s in subs if s.data.get(key) is not None])


def share_of(pred: Callable[[Submission], bool]) -> Agg:
    return lambda subs: _pct(sum(1 for s in subs if pred(s)), len(subs)) if subs else None


def ratio_of(num: str, den: str) -> Agg:
    def fn(subs: list[Submission]) -> float | None:
        d = sum(s.data.get(den) or 0 for s in subs)
        return _pct(sum(s.data.get(num) or 0 for s in subs), d) if d else None
    return fn


def weighted_avg(key: str, weight: str) -> Agg:
    def fn(subs: list[Submission]) -> float | None:
        pairs = [(s.data[key], s.data.get(weight) or 0) for s in subs if s.data.get(key) is not None]
        w = sum(p[1] for p in pairs)
        return round(sum(v * n for v, n in pairs) / w, 1) if w else None
    return fn


def line_chart(key: str, title: str, subtitle: str, subs: list[Submission], series: list[tuple[str, Agg]],
               target: float | None = None) -> dict:
    """One point per month for each series (at most two, on one shared scale)."""
    buckets: dict[str, list[Submission]] = defaultdict(list)
    for s in subs:
        buckets[_month(s)].append(s)
    months, data = [], [[] for _ in series]
    for m in sorted(buckets):
        values = [fn(buckets[m]) for _, fn in series]
        if any(v is None for v in values):
            continue
        months.append(m)
        for d, v in zip(data, values):
            d.append(round(v, 2))
    return {"key": key, "type": "line", "title": title, "subtitle": subtitle, "x": [_month_label(m) for m in months],
            "series": [{"name": n, "data": d} for (n, _), d in zip(series, data)], "target": target,
            "unit": "%" if subtitle.rstrip().endswith("(%)") else ""}


def _bar_month_label(m: str, ctx: Ctx) -> str:
    """Counts for a month cut short by the period say so ("1-8 Dec"), so they do not read as a slump."""
    first = date.fromisoformat(m + "-01")
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    lo, hi = max(first, ctx.start), min(last, ctx.end)
    return f"{first:%b}" if (lo, hi) == (first, last) else f"{lo.day}\u2013{hi.day} {first:%b}"


def monthly_bars(ctx: Ctx, key: str, title: str, subtitle: str, subs: list[Submission],
                 series: list[tuple[str, Callable[[Submission], bool]]]) -> dict:
    months = sorted({_month(s) for s in subs})
    return {"key": key, "type": "bar", "title": title, "subtitle": subtitle, "x": [_bar_month_label(m, ctx) for m in months],
            "series": [{"name": n, "data": [sum(1 for s in subs if _month(s) == m and pred(s)) for m in months]} for n, pred in series]}


def field_def(ctx: Ctx, template_code: str, key: str) -> dict:
    tpl = ctx.templates.get(template_code)
    return next((f for f in (tpl.fields if tpl else []) if f["key"] == key), {"key": key})


def choice_rows(ctx: Ctx, key: str, title: str, subtitle: str, subs: list[Submission], template_code: str, field_key: str,
                series_name: str) -> dict:
    """How often each answer to a choice question came up, most common first (leaves out "none")."""
    fdef = field_def(ctx, template_code, field_key)
    counts: Counter = Counter()
    for s in subs:
        v = s.data.get(field_key)
        for o in v if isinstance(v, list) else ([v] if v is not None else []):
            if o != "none":
                counts[o] += 1
    opts = [o for o, _ in counts.most_common()]
    return {"key": key, "type": "stacked", "title": title, "subtitle": subtitle,
            "x": [flow_engine.option_text(fdef, o, "en") for o in opts], "series": [{"name": series_name, "data": [counts[o] for o in opts]}]}


METRICS: dict[str, Callable[[Ctx], dict]] = {}
TABLES: dict[str, Callable[[Ctx], dict]] = {}
VIEWS: dict[str, Callable[[Ctx, dict], "dict | None"]] = {}


def metric(code: str):
    def deco(fn):
        METRICS[code] = fn
        return fn
    return deco


def table(code: str):
    def deco(fn):
        TABLES[code] = fn
        return fn
    return deco


def view(code: str):
    """Registers a tab's view: it fills `out` (cards, charts, table, attention) and returns its headline
    as {"card_key", "text", "note"}, or None."""
    def deco(fn):
        VIEWS[code] = fn
        return fn
    return deco


# ---------------------------------------------------------------- PBL


def _pbl_running(ctx: Ctx) -> set[int]:
    return _schools_with(ctx.within(ctx.by("pbl_session_log"), 21))


def _pbl_visited(ctx: Ctx) -> set[int]:
    return _schools_with(ctx.within(ctx.by("pbl_brp_visit"), 30))


def _pbl_latest_score(ctx: Ctx) -> dict[int, int]:
    latest = _latest_per([s for s in ctx.by("pbl_brp_visit") if s.data.get("observation_score")], lambda s: s.school_id)
    return {k: v.data["observation_score"] for k, v in latest.items()}


def _pbl_attention(ctx: Ctx) -> set[int]:
    running, visited, score = _pbl_running(ctx), _pbl_visited(ctx), _pbl_latest_score(ctx)
    flagged = set()
    for s in ctx.schools:
        flags = (s.id not in running) + (s.id not in visited) + (score.get(s.id, 4) <= 2)
        if flags >= 2:
            flagged.add(s.id)
    return flagged


@metric("pbl.schools_running")
def _(ctx: Ctx):
    n, total = len(_pbl_running(ctx)), len(ctx.schools)
    p = _pct(n, total)
    return card("pbl.schools_running", "Schools running PBL", n, f"{n:,} of {total:,}", f"{p:.0f}% had a session in the last 3 weeks", _status(p, 80, 60))


@metric("pbl.sessions")
def _(ctx: Ctx):
    n = len(ctx.by("pbl_session_log"))
    prev = _previous_count(ctx, "pbl_session_log")
    sub = f"{'+' if n >= prev else ''}{_pct(n - prev, prev):.0f}% vs previous period" if prev else "in selected period"
    return card("pbl.sessions", "PBL sessions logged", n, f"{n:,}", sub, "good" if n >= prev else "warn")


@metric("pbl.teachers_active")
def _(ctx: Ctx):
    active = {s.user_id for s in ctx.by("pbl_session_log")}
    total = _count_users(ctx, "teacher")
    return card("pbl.teachers_active", "Teachers active in PBL", len(active), f"{len(active):,}", f"of {total:,} PBL teachers", "neutral")


@metric("pbl.brp_coverage")
def _(ctx: Ctx):
    p = _pct(len(_pbl_visited(ctx)), len(ctx.schools))
    return card("pbl.brp_coverage", "BRP visit coverage", p, f"{p:.0f}%", "schools visited in the last 30 days", _status(p, 75, 55))


@metric("pbl.observation_score")
def _(ctx: Ctx):
    v = _avg([s.data["observation_score"] for s in ctx.by("pbl_brp_visit") if s.data.get("observation_score")])
    return card("pbl.observation_score", "Avg. observation score", v, f"{v} of 4" if v else "-", "target 3.0", _status(v or 0, 3.0, 2.5))


@metric("pbl.needs_attention")
def _(ctx: Ctx):
    n = len(_pbl_attention(ctx))
    return card("pbl.needs_attention", "Schools needing attention", n, f"{n:,}", "with two or more warning signs", "bad" if n else "good")


@table("pbl.blocks")
def _(ctx: Ctx):
    running, visited = _pbl_running(ctx), _pbl_visited(ctx)
    visits = ctx.by("pbl_brp_visit")

    def row(a: Area) -> dict:
        ids = a.ids
        r, v = _pct(len(ids & running), len(ids)), _pct(len(ids & visited), len(ids))
        score = _avg([s.data["observation_score"] for s in visits if s.school_id in ids and s.data.get("observation_score")])
        status = "On track" if r >= 80 and v >= 70 else "Needs support" if r < 70 or v < 50 else "Watch"
        return {"schools": len(ids), "running": _share(len(ids & running), len(ids)), "visits": _share(len(ids & visited), len(ids)),
                "score": score if score else "-", "status": status}
    return area_table(ctx, "Blocks at a glance", [("schools", "Schools"), ("running", "Running PBL"),
                                                  ("visits", "BRP visits (30 days)"), ("score", "Observation score"), ("status", "Status")], row)


def _pbl_extras(ctx: Ctx, out: dict) -> None:
    sessions = ctx.by("pbl_session_log")
    counts = Counter((str(s.data.get("grade")), s.data.get("subject")) for s in sessions)
    grades = ["6", "7", "8"]
    out["charts"].append({
        "key": "sessions_by_grade", "type": "bar", "title": "PBL sessions by grade and subject",
        "subtitle": "Selected period", "x": [f"Grade {g}" for g in grades],
        "series": [{"name": "Science", "data": [counts[(g, "science")] for g in grades]},
                   {"name": "Maths", "data": [counts[(g, "maths")] for g in grades]}]})
    out["charts"].append(_monthly_avg_chart(ctx, "pbl_brp_visit", "observation_score",
                                            "Classroom observation score by month", "Average BRP rubric score (1-4)", target=3.0))
    running, visited = _pbl_running(ctx), _pbl_visited(ctx)
    no_session = [s for s in ctx.schools if s.id not in running]
    worst = Counter(ctx.geo_names.get(s.block_code, s.block_code) for s in no_session).most_common(2)
    if no_session:
        out["alerts"].append({"level": "bad", "text": f"{plural(len(no_session), 'school')}: no PBL session in 3 weeks"
                              + (f" (most in {', '.join(b for b, _ in worst)})" if worst else "")})
    not_visited = len(ctx.schools) - len(visited)
    if not_visited:
        out["alerts"].append({"level": "warn", "text": f"{plural(not_visited, 'school')} not visited by a BRP in 30 days"})
    latest_visits = _latest_per(ctx.by("pbl_brp_visit"), lambda s: s.school_id)
    missing = sum(1 for s in latest_visits.values() if s.data.get("materials_available") is False)
    if missing:
        out["alerts"].append({"level": "warn", "text": f"{plural(missing, 'school')} reported missing PBL materials at the last visit"})


# ---------------------------------------------------------------- STEP


def _latest_checkins(ctx: Ctx) -> dict[int, Submission]:
    return _latest_per(ctx.by("step_indicator_checkin"), lambda s: s.school_id)


@metric("step.schools")
def _(ctx: Ctx):
    n = len(ctx.schools)
    return card("step.schools", "STEP schools", n, f"{n:,}", f"in {plural(len(ctx.blocks()), 'block')}", "neutral")


@metric("step.checkin_rate")
def _(ctx: Ctx):
    month = ctx.end.strftime("%Y-%m")
    prev_month = (ctx.end.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    done = {s.school_id for s in ctx.by("step_indicator_checkin") if s.data.get("month") in (month, prev_month)}
    p = _pct(len(done), len(ctx.schools))
    return card("step.checkin_rate", "Monthly check-in done", p, f"{p:.0f}%", "schools reporting this or last month", _status(p, 80, 60))


@metric("step.attendance")
def _(ctx: Ctx):
    v = _avg([s.data["attendance_pct"] for s in _latest_checkins(ctx).values() if s.data.get("attendance_pct") is not None])
    return card("step.attendance", "Student attendance", v, f"{v:.0f}%" if v else "-", "latest check-in, average", _status(v or 0, 85, 75))


@metric("step.learning")
def _(ctx: Ctx):
    v = _avg([s.data["assessment_avg_pct"] for s in _latest_checkins(ctx).values() if s.data.get("assessment_avg_pct") is not None])
    return card("step.learning", "Student learning (assessment)", v, f"{v:.0f}%" if v else "-", "average score, latest assessment", _status(v or 0, 60, 45))


@metric("step.teacher_practice")
def _(ctx: Ctx):
    v = _avg([s.data["teacher_practice_score"] for s in _latest_checkins(ctx).values() if s.data.get("teacher_practice_score")])
    return card("step.teacher_practice", "Teacher practice score", v, f"{v} of 4" if v else "-", "from classroom observations", _status(v or 0, 3.0, 2.5))


@metric("step.crp_coverage")
def _(ctx: Ctx):
    p = _pct(len(_schools_with(ctx.within(ctx.by("step_crp_visit"), 30))), len(ctx.schools))
    return card("step.crp_coverage", "CRP visit coverage", p, f"{p:.0f}%", "schools visited in the last 30 days", _status(p, 75, 55))


@table("step.blocks")
def _(ctx: Ctx):
    checkins = _latest_checkins(ctx)
    visited = _schools_with(ctx.within(ctx.by("step_crp_visit"), 30))

    def row(a: Area) -> dict:
        ids = a.ids
        mine = [checkins[i] for i in ids if i in checkins]
        att = _avg([c.data["attendance_pct"] for c in mine if c.data.get("attendance_pct") is not None])
        learn = _avg([c.data["assessment_avg_pct"] for c in mine if c.data.get("assessment_avg_pct") is not None])
        v = _pct(len(ids & visited), len(ids))
        status = "On track" if (learn or 0) >= 55 and v >= 70 else "Watch" if (learn or 0) >= 45 else "Needs support"
        return {"schools": len(ids), "attendance": _pct_text(att), "learning": _pct_text(learn),
                "community": _share(sum(1 for c in mine if c.data.get("sdmc_meeting_held")), len(ids)),
                "visits": _share(len(ids & visited), len(ids)), "status": status}
    return area_table(ctx, "Blocks at a glance", [("schools", "Schools"), ("attendance", "Attendance"), ("learning", "Learning"),
                                                  ("community", "SDMC meeting held"), ("visits", "CRP visits (30 days)"), ("status", "Status")], row)


def _step_extras(ctx: Ctx, out: dict) -> None:
    out["charts"].append(_monthly_avg_chart(ctx, "step_indicator_checkin", "assessment_avg_pct",
                                            "Student learning by month", "Average assessment score (%)", target=60))
    out["charts"].append(_monthly_avg_chart(ctx, "step_indicator_checkin", "attendance_pct",
                                            "Student attendance by month", "Average attendance (%)", target=85))
    checkins = _latest_checkins(ctx)
    low = sum(1 for c in checkins.values() if (c.data.get("attendance_pct") or 100) < 70)
    if low:
        out["alerts"].append({"level": "bad", "text": f"{plural(low, 'school')} reported attendance below 70%"})
    broken = len({s.school_id for s in ctx.within(ctx.by("step_stem_lab_log"), 30) if s.data.get("equipment_working") is False})
    if broken:
        out["alerts"].append({"level": "warn", "text": f"{plural(broken, 'STEM lab')} reported equipment problems in the last 30 days"})
    missing = len(ctx.schools) - len(checkins)
    if missing:
        out["alerts"].append({"level": "warn", "text": f"{plural(missing, 'school')} not checked in during this period"})


# ---------------------------------------------------------------- MIP (shared module)


def _mip_latest(ctx: Ctx) -> dict[tuple, Submission]:
    return _latest_per(ctx.by("mip_progress_update"), lambda s: (s.school_id, s.data.get("project")))


@metric("mip.schools_with_projects")
def _(ctx: Ctx):
    n = len(_schools_with(ctx.by("mip_progress_update")))
    p = _pct(n, len(ctx.schools))
    return card("mip.schools_with_projects", "Schools with an active project", n, f"{n:,}", f"{p:.0f}% of programme schools", _status(p, 70, 45))


@metric("mip.updates")
def _(ctx: Ctx):
    n = len(ctx.by("mip_progress_update"))
    return card("mip.updates", "Project updates", n, f"{n:,}", "in selected period")


def _mip_status_card(status: str, label: str):
    def fn(ctx: Ctx):
        n = sum(1 for s in _mip_latest(ctx).values() if s.data.get("status") == status)
        return card(f"mip.{status}", label, n, f"{n:,}", "projects, latest status")
    return fn


METRICS["mip.started"] = _mip_status_card("started", "Started")
METRICS["mip.in_progress"] = _mip_status_card("in_progress", "In progress")
METRICS["mip.submitted"] = _mip_status_card("submitted", "Submitted")


@metric("mip.avg_progress")
def _(ctx: Ctx):
    v = _avg([s.data["percent_complete"] for s in _mip_latest(ctx).values() if s.data.get("percent_complete") is not None])
    return card("mip.avg_progress", "Average progress", v, f"{v:.0f}%" if v else "-", "tasks complete, latest update", _status(v or 0, 60, 35))


@table("mip.blocks")
def _(ctx: Ctx):
    latest = _mip_latest(ctx)

    def row(a: Area) -> dict:
        ids = a.ids
        mine = [s for (sid, _), s in latest.items() if sid in ids]
        statuses = Counter(s.data.get("status") for s in mine)
        prog = _avg([s.data["percent_complete"] for s in mine if s.data.get("percent_complete") is not None])
        return {"schools": len(ids), "with_project": len({s.school_id for s in mine}), "started": statuses["started"],
                "in_progress": statuses["in_progress"], "submitted": statuses["submitted"], "progress": _pct_text(prog)}
    return area_table(ctx, "Improvement projects by block", [
        ("schools", "Schools"), ("with_project", "Projects" if len(ctx.schools) == 1 else "With a project"), ("started", "Started"),
        ("in_progress", "In progress"), ("submitted", "Submitted"), ("progress", "Avg. progress")], row)


def _mip_extras(ctx: Ctx, out: dict) -> None:
    latest = _mip_latest(ctx)
    by_project = Counter(s.data.get("project") for s in latest.values())
    projects = [p for p, _ in by_project.most_common()]
    project_def = field_def(ctx, "mip_progress_update", "project")
    out["charts"].append({"key": "mip_projects", "type": "stacked", "title": "Projects schools are working on",
                          "subtitle": "Latest status per school and project", "x": [flow_engine.option_text(project_def, p, "en") for p in projects],
                          "series": [{"name": st.replace("_", " ").capitalize(),
                                      "data": [sum(1 for s in latest.values() if s.data.get("project") == p and s.data.get("status") == st) for p in projects]}
                                     for st in ("started", "in_progress", "submitted")]})
    stuck = sum(1 for s in latest.values() if s.data.get("blocker"))
    if stuck:
        out["alerts"].append({"level": "warn", "text": f"{plural(stuck, 'project')} reported a blocker in their latest update"})


# ---------------------------------------------------------------- common / all programmes


@metric("common.schools")
def _(ctx: Ctx):
    n = len(ctx.schools)
    return card("common.schools", "Schools", n, f"{n:,}", "each school counted once", "neutral")


@metric("common.reports")
def _(ctx: Ctx):
    n = len(ctx.subs)
    return card("common.reports", "Reports received", n, f"{n:,}", "in selected period", "neutral")


@metric("common.reporters")
def _(ctx: Ctx):
    n = len({s.user_id for s in ctx.subs})
    return card("common.reporters", "People reporting", n, f"{n:,}", "teachers, HTs, CRPs, BRPs", "neutral")


@metric("common.voice_share")
def _(ctx: Ctx):
    p = _pct(sum(1 for s in ctx.subs if s.channel in SPOKEN), len(ctx.subs))
    return card("common.voice_share", "Reported by voice", p, f"{p:.0f}%", "voice note or AI call", "neutral")


@metric("common.needs_review")
def _(ctx: Ctx):
    n = sum(1 for s in ctx.subs if s.status == "needs_review")
    return card("common.needs_review", "Waiting for review", n, f"{n:,}", "AI-drafted reports to check", "warn" if n else "good")


@table("common.blocks")
def _(ctx: Ctx):
    def row(a: Area) -> dict:
        mine = [s for s in ctx.subs if s.school_id in a.ids]
        return {"schools": len(a.ids), "reports": len(mine), "reporting": _share(len(_schools_with(mine)), len(a.ids))}
    return area_table(ctx, "Blocks at a glance", [("schools", "Schools"), ("reports", "Reports"), ("reporting", "Schools reporting")], row)


def _all_programmes_table(ctx: Ctx) -> dict:
    rows = []
    for prog in user_programmes(ctx.db, ctx.user):
        schools = scoped_schools(ctx.db, ctx.user, [prog.code], ctx._cache["geo"])
        ids = {s.id for s in schools}
        mine = [s for s in ctx.subs if s.programme_code == prog.code]
        last = max((s.report_date for s in mine), default=None)
        rows.append({"programme": prog.name, "programme_code": prog.code, "schools": len(ids), "reports": f"{len(mine):,}",
                     "reporting": f"{_pct(len(_schools_with(mine) & ids), len(ids)):.0f}%",
                     "last": last.isoformat() if last else "-"})
    return {"title": "Programmes at a glance", "columns": [
        {"key": "programme", "label": "Programme"}, {"key": "schools", "label": "Schools"},
        {"key": "reports", "label": "Reports"}, {"key": "reporting", "label": "Schools reporting"},
        {"key": "last", "label": "Latest report"}], "rows": rows}


SPOKEN = ("voice", "call")


def _all_extras(ctx: Ctx, out: dict) -> None:
    out["charts"].append(monthly_bars(ctx, "all.reports_by_month", "Reports by month", "All programmes, by how they came in", ctx.subs, [
        ("Spoken (voice note or AI call)", lambda s: s.channel in SPOKEN), ("Written (form or photo)", lambda s: s.channel not in SPOKEN)]))
    review = sum(1 for s in ctx.subs if s.status == "needs_review")
    if review:
        out["alerts"].append({"level": "warn", "text": f"{plural(review, 'AI-drafted report')} waiting for a person to check"})
    recent = ctx.within(ctx.subs, 30)
    for prog in user_programmes(ctx.db, ctx.user):
        ids = {s.id for s in scoped_schools(ctx.db, ctx.user, [prog.code], ctx._cache["geo"])}
        if not ids:
            continue
        silent = len(ids - _schools_with([s for s in recent if s.programme_code == prog.code]))
        if prog.status == "overview_only":
            out["alerts"].append({"level": "neutral", "text": f"{prog.name} has no report types yet; they are being designed with the programme team"})
        elif silent:
            level = "bad" if silent / len(ids) > 0.25 else "warn"
            out["alerts"].append({"level": level, "text": f"{prog.name}: {plural(silent, 'school')} sent no report in 30 days"})


# ---------------------------------------------------------------- shared pieces


def _previous_count(ctx: Ctx, template_code: str) -> int:
    length = (ctx.end - ctx.start).days + 1
    p_end, p_start = ctx.start - timedelta(days=1), ctx.start - timedelta(days=length)
    if not ctx.school_ids:
        return 0
    stmt = select(func.count(Submission.id)).where(
        Submission.template_code == template_code, Submission.report_date.between(p_start, p_end),
        Submission.school_id.in_(ctx.school_ids), Submission.status != "rejected")
    return ctx.db.scalar(stmt) or 0


def _count_users(ctx: Ctx, role: str) -> int:
    from app.models import UserProgramme
    codes = {s.imis_code for s in ctx.schools}
    if not codes:
        return 0
    stmt = select(func.count(User.id)).join(UserProgramme, UserProgramme.user_id == User.id).where(
        User.role == role, User.scope_level == "school", User.scope_code.in_(codes),
        UserProgramme.programme_code.in_(ctx.programme_codes))
    return ctx.db.scalar(stmt) or 0


def _monthly_avg_chart(ctx: Ctx, template_code: str, key: str, title: str, subtitle: str, target: float | None = None) -> dict:
    subs = [s for s in ctx.by(template_code) if s.data.get(key) is not None]
    return line_chart(f"{template_code}.{key}", title, subtitle, subs, [(title, avg_of(key))], target)


def summarise(sub: Submission, tpl: Template | None, lang: str = "en", n: int = 3) -> str:
    if tpl is None:
        return ""
    parts = []
    for f in tpl.fields:
        if f["key"] in sub.data and f["type"] not in ("date", "month", "photo") and len(parts) < n:
            parts.append(f"{flow_engine.t(f.get('label'), lang)}: {flow_engine.display_value(f, sub.data[f['key']], lang)}")
    return "; ".join(parts)


def latest_rows(ctx: Ctx, subs: list[Submission], limit: int = 12) -> list[dict]:
    users = {}
    out = []
    for s in sorted(subs, key=lambda x: (x.report_date, x.id), reverse=True)[:limit]:
        if s.user_id not in users:
            users[s.user_id] = ctx.db.get(User, s.user_id)
        school = ctx.school(s.school_id)
        tpl = ctx.templates.get(s.template_code)
        out.append({"id": s.id, "date": s.report_date.isoformat(), "channel": s.channel, "status": s.status,
                    "template": tpl.name if tpl else s.template_code, "role": users[s.user_id].role if users[s.user_id] else "",
                    "school": school.name if school else "", "block": ctx.geo_names.get(school.block_code, "") if school else "",
                    "summary": summarise(s, tpl, ctx.user.language)})
    return out


# ---------------------------------------------------------------- headline


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def headline(out: dict, programme: Programme | None, view: dict, n_programmes: int, spec: dict | None = None) -> dict | None:
    """One plain-language sentence per view, led by its most important figure."""
    cards = {c["key"]: c for c in out["cards"]}
    rows = (out["table"] or {}).get("rows", [])
    unit = (out["table"] or {}).get("level") or "block"   # block, cluster or school: whatever the table shows

    def h(key: str, text: str, note: str = "") -> dict | None:
        c = cards.get(key)
        return {"card_key": key, "figure": c["display"], "text": text, "note": note} if c else None

    if spec:
        return h(spec["card_key"], spec["text"], spec.get("note", ""))

    code, kind = (programme.code if programme else ALL), view.get("kind")
    if code == ALL:
        return h("common.schools", f"schools across {n_programmes} programmes, each counted once.",
                 f"{cards['common.reports']['display']} reports in this period, {cards['common.voice_share']['display']} of them by voice.")
    if kind == "overview" and code == "pbl":
        weak = [r["area"] for r in rows if r.get("status") == "Needs support"]
        return h("pbl.schools_running", "schools ran a PBL session in the last 3 weeks.",
                 f"{_join(weak)} need the most support." if weak else f"Every {unit} is on track or close to it.")
    if kind == "overview" and code == "step":
        watch = [r["area"] for r in rows if r.get("status") != "On track"]
        return h("step.checkin_rate", "of STEP schools sent their monthly check-in this month or last.",
                 f"{_join(watch)} {'is' if len(watch) == 1 else 'are'} behind the others." if watch else f"Every {unit} is on track.")
    if code == "shikshagraha" or view.get("module") == "mip":
        sub, avg = cards.get("mip.submitted"), cards.get("mip.avg_progress")
        return h("mip.schools_with_projects", "schools are working on an improvement project.",
                 f"{sub['display']} projects submitted so far; average progress is {avg['display']}." if sub and avg else "")
    if kind == "overview" and programme and programme.status == "overview_only":
        return h("common.schools", f"schools are part of {programme.name}.",
                 "Reporting templates for this programme are still being designed with the programme team.")
    if out["templates"] and "view.reports" in cards:
        names = _join([t["name"] for t in out["templates"]])
        return h("view.reports", f"{names} reports in this period.", f"Sent from {cards['view.schools']['display']} schools.")
    return None


# ---------------------------------------------------------------- entry point


def _has_reports(db: Session, codes: list[str], school_ids: list[int], template_codes: set[str] | None = None) -> bool:
    """Has this programme (or tab) had any report at all, in any period? False means it is just set up."""
    if not school_ids or template_codes == set():
        return False
    q = select(Submission.id).where(Submission.programme_code.in_(codes), Submission.school_id.in_(school_ids),
                                    Submission.status != "rejected")
    if template_codes is not None:
        q = q.where(Submission.template_code.in_(template_codes))
    return db.scalar(q.limit(1)) is not None


def build(db: Session, user: User, programme_code: str, view_code: str, start: date, end: date,
          geo: GeoFilter | None = None) -> dict:
    progs = user_programmes(db, user)
    allowed = {p.code: p for p in progs}
    geo = geo or GeoFilter()

    if programme_code == ALL:
        programme, codes = None, list(allowed)
        view = {"code": "overview", "name": "Overview", "kind": "overview",
                "cards": ["common.schools", "common.reports", "common.reporters", "common.voice_share", "common.needs_review"]}
    else:
        if programme_code not in allowed:
            raise PermissionError(f"no access to programme {programme_code!r}")
        programme, codes = allowed[programme_code], [programme_code]
        view = next((v for v in programme.views if v["code"] == view_code), None)
        if view is None:
            raise LookupError(f"programme {programme_code!r} has no view {view_code!r}")

    schools = scoped_schools(db, user, codes, geo)
    ids = [s.id for s in schools]
    subs = list(db.scalars(select(Submission).where(
        Submission.programme_code.in_(codes), Submission.report_date.between(start, end),
        Submission.school_id.in_(ids), Submission.status != "rejected"))) if ids else []
    templates = {t.code: t for t in db.scalars(select(Template))}
    geo_names = {g.code: g.name for g in db.scalars(select(GeoUnit))}
    ctx = Ctx(db, user, programme, codes, schools, start, end, subs, templates, geo_names)
    ctx._cache["geo"] = geo

    out: dict = {
        "programme": {"code": programme.code, "name": programme.name, "status": programme.status} if programme
        else {"code": ALL, "name": "All programmes", "status": "active"},
        "view": {k: view[k] for k in ("code", "name", "kind") if k in view},
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "sample_data": any(s.is_sample for s in subs[:50]),
        "cards": [], "table": None, "charts": [], "alerts": [], "attention": None, "latest": [], "templates": [], "message": "",
        "headline": None,
        # For the "no reports yet" state: is there anything ever, which forms feed it, how many schools wait.
        "has_reports": True, "report_types": [], "school_count": len(schools),
    }

    kind, spec = view.get("kind"), None
    if kind == "overview":
        out["cards"] = [METRICS[c](ctx) for c in view.get("cards", []) if c in METRICS]
        if programme is None:
            out["table"] = _all_programmes_table(ctx)
            _all_extras(ctx, out)
        elif view.get("table") in TABLES:
            out["table"] = TABLES[view["table"]](ctx)
        extras = {"pbl": _pbl_extras, "step": _step_extras, "shikshagraha": _mip_extras}
        if programme and programme.code in extras:
            extras[programme.code](ctx, out)
        out["latest"] = latest_rows(ctx, subs)
        feeding = [t for t in templates.values() if set(t.programmes) & set(codes)]
        out["report_types"] = [t.name for t in sorted(feeding, key=lambda t: t.name)]
        out["has_reports"] = bool(subs) or _has_reports(db, codes, ids, {t.code for t in feeding})

    else:
        view_templates = [t for t in templates.values() if t.view == view_code and programme and programme.code in t.programmes]
        codes_in_view = {t.code for t in view_templates}
        view_subs = [s for s in subs if s.template_code in codes_in_view]
        out["templates"] = [{"code": t.code, "name": t.name, "roles": t.roles} for t in view_templates]
        out["latest"] = latest_rows(ctx, view_subs, limit=20)
        # A tab built from another tab's reports (Shikshagraha's districts read MIP) counts the programme's forms.
        feeding = view_templates or [t for t in templates.values() if programme and programme.code in t.programmes]
        out["report_types"] = [t.name for t in feeding]
        out["has_reports"] = bool(view_subs) or _has_reports(db, codes, ids, {t.code for t in feeding})
        builder = VIEWS.get(view.get("builder", ""))
        if builder:
            spec = builder(ctx, out)
        elif view_templates:
            reporting = _schools_with(view_subs)
            out["cards"] = [
                card("view.reports", "Reports", len(view_subs), f"{len(view_subs):,}", "in selected period"),
                card("view.schools", "Schools reporting", len(reporting), f"{len(reporting):,} of {len(schools):,}",
                     f"{_pct(len(reporting), len(schools)):.0f}% of programme schools",
                     _status(_pct(len(reporting), len(schools)), 70, 45)),
                card("view.reporters", "People reporting", len({s.user_id for s in view_subs}), f"{len({s.user_id for s in view_subs}):,}"),
            ]
        if not view_templates and not builder:
            out["message"] = "No report type feeds this view yet. It will be added with the programme team."
    out["headline"] = headline(out, programme, view, len(allowed), spec)
    return out


from app.business_logic import dashboard_views  # noqa: E402,F401  (registers each tab's view in VIEWS)
