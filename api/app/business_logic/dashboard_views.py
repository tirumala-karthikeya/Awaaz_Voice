"""Each dashboard tab's own view, built from the questions in its report template.

A view is chosen by `builder:` in programmes.yaml. It fills the tab's cards,
charts (at most two series each, one scale), an area table that drills
block -> cluster -> school, and the schools to follow up, each linked to the
report behind it. It returns the tab's headline.

Thresholds (e.g. attendance below 70%, observation score 2 or lower) are the
demo's working numbers: agree them with each programme team.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from app.business_logic import flow_engine
from app.business_logic.dashboard import (
    METRICS, TABLES, Area, Ctx, FollowUp, _avg, _join, _latest_checkins, _latest_per, _mip_extras, _mip_latest,
    _pbl_latest_score, _pbl_running, _pbl_visited, _pct, _pct_text, _schools_with, _share, _short, _status, area_table,
    avg_of, card, choice_rows, field_def, follow_up, latest_rows, line_chart, monthly_bars, plural, ratio_of, share_of,
    view, weighted_avg,
)
from app.models import Submission


def _last(subs: list[Submission]) -> str:
    return max((s.report_date for s in subs), default=None).isoformat() if subs else "-"


def _visit_status(coverage: float, score: float | None, flagged_share: float) -> str:
    """Visit coverage sets the status; a low score or many open problems (overdue follow-ups,
    missing materials) holds an area that is visited enough at "Watch"."""
    status = "On track" if coverage >= 75 else "Watch" if coverage >= 55 else "Needs support"
    if status == "On track" and ((score is not None and score < 2.5) or flagged_share > 0.25):
        return "Watch"
    return status


# ---------------------------------------------------------------- STEP: Indicators


def _moving(s: Submission) -> bool:
    return s.data.get("leadership_goal_status") in ("in_progress", "achieved")


def _sdmc(s: Submission) -> bool:
    return bool(s.data.get("sdmc_meeting_held"))


@view("step.indicators")
def step_indicators(ctx: Ctx, out: dict) -> dict:
    subs = ctx.by("step_indicator_checkin")
    latest = _latest_checkins(ctx)
    month = ctx.end.strftime("%Y-%m")
    prev_month = (ctx.end.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    current = {s.school_id for s in subs if s.data.get("month") in (month, prev_month)}
    lead = _pct(sum(1 for s in latest.values() if _moving(s)), len(latest))
    comm = _pct(sum(1 for s in latest.values() if _sdmc(s)), len(latest))

    out["cards"] = [METRICS[c](ctx) for c in ("step.learning", "step.attendance", "step.teacher_practice")] + [
        card("step.leadership", "Leadership goals moving", lead, f"{lead:.0f}%", "in progress or achieved, latest check-in", _status(lead, 70, 50)),
        card("step.community", "SDMC meeting held", comm, f"{comm:.0f}%", "of schools, latest check-in", _status(comm, 60, 40)),
        METRICS["step.checkin_rate"](ctx),
    ]
    out["charts"] += [
        line_chart("step.learning_attendance", "Learning and attendance by month", "Average across check-ins (%)", subs,
                   [("Learning (assessment score)", avg_of("assessment_avg_pct")), ("Attendance", avg_of("attendance_pct"))]),
        line_chart("step.leadership_community", "Leadership and community by month", "Share of check-ins (%)", subs,
                   [("Leadership goal moving", share_of(_moving)), ("SDMC meeting held", share_of(_sdmc))]),
    ]

    def row(a: Area) -> dict:
        mine = [latest[i] for i in a.ids if i in latest]
        learn = _avg([c.data["assessment_avg_pct"] for c in mine if c.data.get("assessment_avg_pct") is not None])
        checked = _pct(len(a.ids & current), len(a.ids))
        status = ("On track" if (learn or 0) >= 55 and checked >= 70 else "Watch" if (learn or 0) >= 45 else "Needs support")
        return {"schools": len(a.ids), "checked_in": _share(len(a.ids & current), len(a.ids)),
                "attendance": _pct_text(_avg([c.data["attendance_pct"] for c in mine if c.data.get("attendance_pct") is not None])),
                "learning": _pct_text(learn),
                "practice": _avg([c.data["teacher_practice_score"] for c in mine if c.data.get("teacher_practice_score")]) or "-",
                "leadership": _share(sum(1 for c in mine if _moving(c)), len(mine)) if mine else "-",
                "community": _share(sum(1 for c in mine if _sdmc(c)), len(mine)) if mine else "-",
                "status": status if mine else "No check-in"}
    out["table"] = area_table(ctx, "Indicators by block", [
        ("schools", "Schools"), ("checked_in", "Checked in"), ("attendance", "Attendance"), ("learning", "Learning"),
        ("practice", "Teacher practice"), ("leadership", "Leadership moving"), ("community", "SDMC held"), ("status", "Status")], row)

    items: list[FollowUp] = []
    for s in ctx.schools:
        c = latest.get(s.id)
        if s.id not in current:
            items.append((s.id, "warn", "No check-in this month or last", c))
        if not c:
            continue
        when = date.fromisoformat(c.data["month"] + "-01").strftime("%B") if c.data.get("month") else "latest"
        if c.data.get("attendance_pct") is not None and c.data["attendance_pct"] < 70:
            items.append((s.id, "bad", f"Attendance {c.data['attendance_pct']:.0f}% in the {when} check-in", c))
        if c.data.get("assessment_avg_pct") is not None and c.data["assessment_avg_pct"] < 40:
            items.append((s.id, "bad", f"Assessment average {c.data['assessment_avg_pct']:.0f}% in the {when} check-in", c))
    out["attention"] = follow_up(ctx, items)
    return {"card_key": "step.learning", "text": "average assessment score at the latest check-in.",
            "note": f"Leadership goals are moving in {lead:.0f}% of schools, and {comm:.0f}% held an SDMC meeting."}


# ---------------------------------------------------------------- STEP: Cluster & CRP visits


@view("step.cluster_visits")
def step_cluster_visits(ctx: Ctx, out: dict) -> dict:
    visits = ctx.by("step_crp_visit")
    recent = _schools_with(ctx.within(visits, 30))
    latest = _latest_per(visits, lambda s: s.school_id)
    today = ctx.end.isoformat()
    overdue = {sid: v for sid, v in latest.items() if v.data.get("follow_up_date") and str(v.data["follow_up_date"]) < today}
    scores = {sid: v.data["observation_score"] for sid, v in latest.items() if v.data.get("observation_score")}
    hm = _pct(sum(1 for v in visits if v.data.get("hm_discussion_done")), len(visits))
    score = _avg([v.data["observation_score"] for v in visits if v.data.get("observation_score")])
    classrooms = sum(v.data.get("classrooms_observed") or 0 for v in visits)

    out["cards"] = [
        METRICS["step.crp_coverage"](ctx),
        card("crp.visits", "CRP visits", len(visits), f"{len(visits):,}", "in selected period"),
        card("crp.classrooms", "Classrooms observed", classrooms, f"{classrooms:,}", "across all visits"),
        card("crp.score", "Avg. observation score", score, f"{score} of 4" if score else "-", "target 3.0", _status(score or 0, 3.0, 2.5)),
        card("crp.hm", "Talked with the head teacher", hm, f"{hm:.0f}%", "of visits", _status(hm, 80, 60)),
        card("crp.overdue", "Follow-ups overdue", len(overdue), f"{len(overdue):,}", "agreed date passed, no visit since",
             "warn" if overdue else "good"),
    ]
    out["charts"] += [
        line_chart("crp.score_by_month", "Observation score by month", "Average CRP rubric score (1-4)",
                   [v for v in visits if v.data.get("observation_score")], [("Observation score", avg_of("observation_score"))], target=3.0),
        choice_rows(ctx, "crp.support", "Support schools asked for", "Times asked in CRP visits, selected period",
                    visits, "step_crp_visit", "support_needed", "Visits"),
    ]

    def row(a: Area) -> dict:
        mine = [v for v in visits if v.school_id in a.ids]
        sc = _avg([v.data["observation_score"] for v in mine if v.data.get("observation_score")])
        od = len(a.ids & set(overdue))
        return {"schools": len(a.ids), "visited": _share(len(a.ids & recent), len(a.ids)), "visits": len(mine), "last": _last(mine),
                "score": sc or "-", "overdue": od,
                "status": _visit_status(_pct(len(a.ids & recent), len(a.ids)), sc, od / len(a.ids))}
    out["table"] = area_table(ctx, "CRP visits by block", [
        ("schools", "Schools"), ("visited", "Visited (30 days)"), ("visits", "Visits"), ("last", "Last visit"),
        ("score", "Observation score"), ("overdue", "Follow-ups overdue"), ("status", "Status")], row)

    items: list[FollowUp] = []
    for sid, sc in scores.items():
        if sc <= 2:
            items.append((sid, "bad", f"Observation score {sc} of 4 at the last visit", latest[sid]))
    for sid, v in overdue.items():
        action = v.data.get("action_points")
        items.append((sid, "warn", f"Follow-up was due {_short(str(v.data['follow_up_date']))}" + (f": {action}" if action else ""), v))
    for s in ctx.schools:
        if s.id not in recent:
            items.append((s.id, "warn", "No CRP visit in 30 days" if s.id in latest else "No CRP visit in this period", latest.get(s.id)))
    out["attention"] = follow_up(ctx, items)
    n = len(overdue)
    return {"card_key": "step.crp_coverage", "text": "of STEP schools had a CRP visit in the last 30 days.",
            "note": f"{plural(n, 'school')} {'is' if n == 1 else 'are'} past the agreed follow-up date with no visit since."
            if n else "Every agreed follow-up is still on time."}


# ---------------------------------------------------------------- STEP: STEM labs


@view("step.stem_labs")
def step_stem_labs(ctx: Ctx, out: dict) -> dict:
    logs = ctx.by("step_stem_lab_log")
    labs = _schools_with(logs)
    latest = _latest_per(logs, lambda s: s.school_id)
    broken = {sid: s for sid, s in latest.items() if s.data.get("equipment_working") is False}
    active = _schools_with(ctx.within(logs, 30))
    attendances = sum(s.data.get("students_present") or 0 for s in logs)
    per_session = attendances / len(logs) if logs else None

    out["cards"] = [
        card("stem.sessions", "STEM lab sessions", len(logs), f"{len(logs):,}", "in selected period"),
        card("stem.labs", "Labs reporting", len(labs), f"{len(labs):,}", f"{len(active):,} had a session in the last 30 days",
             _status(_pct(len(active), len(labs)), 80, 60) if labs else "neutral"),
        card("stem.attendances", "Student attendances", attendances, f"{attendances:,}", "students present, added across sessions"),
        card("stem.per_session", "Students per session", per_session, f"{per_session:.0f}" if per_session else "-", "on average"),
        card("stem.broken", "Labs with an equipment problem", len(broken), f"{len(broken):,}", "at their latest session",
             "bad" if broken else "good"),
    ]
    grades = sorted({int(s.data["grade"]) for s in logs if s.data.get("grade") is not None})
    by_grade = Counter(int(s.data["grade"]) for s in logs if s.data.get("grade") is not None)
    out["charts"] += [
        {"key": "stem.by_grade", "type": "bar", "title": "Sessions by grade", "subtitle": "Selected period",
         "x": [f"Grade {g}" for g in grades], "series": [{"name": "Sessions", "data": [by_grade[g] for g in grades]}]},
        monthly_bars(ctx, "stem.by_month", "Sessions by month", "Whether the equipment worked", logs, [
            ("Equipment worked", lambda s: s.data.get("equipment_working") is not False),
            ("Equipment problem", lambda s: s.data.get("equipment_working") is False)]),
    ]

    def row(a: Area) -> dict | None:
        ids = a.ids & labs
        if not ids:
            return None
        mine = [s for s in logs if s.school_id in ids]
        b, act = len(ids & set(broken)), len(ids & active)
        status = "Needs support" if b / len(ids) > 0.25 else "Watch" if b or act < len(ids) else "On track"
        return {"schools": len(ids), "active": _share(act, len(ids)), "sessions": len(mine),
                "attendances": sum(s.data.get("students_present") or 0 for s in mine), "last": _last(mine),
                "broken": ("Yes" if b else "No") if a.level == "school" else b, "status": status}
    out["table"] = area_table(ctx, "STEM labs by block", [
        ("schools", "Labs"), ("active", "Session in 30 days"), ("sessions", "Sessions"), ("attendances", "Student attendances"),
        ("last", "Last session"), ("broken", "Equipment problem"), ("status", "Status")], row)

    items: list[FollowUp] = []
    for sid, s in broken.items():
        issue = s.data.get("equipment_issue")
        items.append((sid, "bad", f"Equipment problem: {issue}" if issue else "Equipment not working", s))
    for sid in labs - active:
        items.append((sid, "warn", "No lab session in 30 days", latest.get(sid)))
    out["attention"] = follow_up(ctx, items, "Labs to follow up")
    return {"card_key": "stem.sessions", "text": f"STEM lab sessions in {plural(len(labs), 'lab')} this period.",
            "note": f"{plural(len(broken), 'lab')} reported an equipment problem at the latest session."
            if broken else "Every lab's equipment worked at its latest session."}


# ---------------------------------------------------------------- PBL: Sessions

STAGES = ("launch", "investigation", "presentation", "reflection")


@view("pbl.sessions")
def pbl_sessions(ctx: Ctx, out: dict) -> dict:
    sessions = ctx.by("pbl_session_log")
    running = _pbl_running(ctx)
    latest = _latest_per(sessions, lambda s: s.school_id)
    took_part = ratio_of("students_present", "students_enrolled")(sessions)
    challenged = [s for s in sessions if s.data.get("challenges")]
    ch = _pct(len(challenged), len(sessions))

    out["cards"] = [METRICS[c](ctx) for c in ("pbl.sessions", "pbl.schools_running", "pbl.teachers_active")] + [
        card("pbl.took_part", "Students taking part", took_part, _pct_text(took_part), "of enrolled students, across sessions",
             _status(took_part or 0, 85, 75)),
        card("pbl.challenges", "Sessions with a challenge", len(challenged), f"{len(challenged):,}", f"{ch:.0f}% of sessions",
             "warn" if ch > 25 else "neutral"),
    ]
    stage_def = field_def(ctx, "pbl_session_log", "stage")
    counts = Counter((s.data.get("stage"), s.data.get("subject")) for s in sessions)
    out["charts"] += [
        {"key": "pbl.by_stage", "type": "bar", "title": "Sessions by project stage", "subtitle": "Selected period",
         "x": [flow_engine.option_text(stage_def, st, "en") for st in STAGES],
         "series": [{"name": "Science", "data": [counts[(st, "science")] for st in STAGES]},
                    {"name": "Maths", "data": [counts[(st, "maths")] for st in STAGES]}]},
        line_chart("pbl.took_part_by_month", "Students taking part by month", "Present as a share of enrolled (%)", sessions,
                   [("Students taking part", ratio_of("students_present", "students_enrolled"))]),
    ]

    def row(a: Area) -> dict:
        mine = [s for s in sessions if s.school_id in a.ids]
        r = _pct(len(a.ids & running), len(a.ids))
        return {"schools": len(a.ids), "running": _share(len(a.ids & running), len(a.ids)), "sessions": len(mine),
                "took_part": _pct_text(ratio_of("students_present", "students_enrolled")(mine)),
                "challenges": sum(1 for s in mine if s.data.get("challenges")), "last": _last(mine),
                "status": "On track" if r >= 80 else "Watch" if r >= 60 else "Needs support"}
    out["table"] = area_table(ctx, "Sessions by block", [
        ("schools", "Schools"), ("running", "Session in 3 weeks"), ("sessions", "Sessions"), ("took_part", "Students taking part"),
        ("challenges", "Challenges"), ("last", "Last session"), ("status", "Status")], row)

    items: list[FollowUp] = []
    for s in ctx.schools:
        if s.id not in running:
            items.append((s.id, "bad", "No PBL session in 3 weeks" if s.id in latest else "No PBL session in this period", latest.get(s.id)))
    for sid, s in latest.items():
        if s.data.get("challenges") and (ctx.end - s.report_date).days < 30:
            items.append((sid, "warn", f"Challenge: {s.data['challenges']}", s))
    out["attention"] = follow_up(ctx, items)
    return {"card_key": "pbl.sessions", "text": "PBL sessions logged in this period.",
            "note": f"Students took part {_pct_text(took_part)} of the time, and {len(running):,} of {len(ctx.schools):,} schools "
                    "ran a session in the last 3 weeks."}


# ---------------------------------------------------------------- PBL: BRP visits & observations


@view("pbl.brp_visits")
def pbl_brp_visits(ctx: Ctx, out: dict) -> dict:
    visits = ctx.by("pbl_brp_visit")
    visited = _pbl_visited(ctx)
    latest = _latest_per(visits, lambda s: s.school_id)
    scores = _pbl_latest_score(ctx)
    low = {sid for sid, sc in scores.items() if sc <= 2}
    missing = {sid: v for sid, v in latest.items() if v.data.get("materials_available") is False}
    observed = sum(1 for v in visits if v.data.get("session_observed"))

    out["cards"] = [
        METRICS["pbl.brp_coverage"](ctx),
        card("brp.visits", "BRP visits", len(visits), f"{len(visits):,}", "in selected period"),
        card("brp.observed", "Sessions observed", observed, f"{observed:,}", f"{_pct(observed, len(visits)):.0f}% of visits"),
        METRICS["pbl.observation_score"](ctx),
        card("brp.low", "Scored 2 or lower", len(low), f"{len(low):,}", "schools, latest observation", "bad" if low else "good"),
        card("brp.materials", "Materials missing", len(missing), f"{len(missing):,}", "schools, latest visit", "warn" if missing else "good"),
    ]
    out["charts"] += [
        line_chart("brp.score_by_month", "Observation score by month", "Average BRP rubric score (1-4)",
                   [v for v in visits if v.data.get("observation_score")], [("Observation score", avg_of("observation_score"))], target=3.0),
        choice_rows(ctx, "brp.support", "Support schools asked for", "Times asked in BRP visits, selected period",
                    visits, "pbl_brp_visit", "support_needed", "Visits"),
    ]

    def row(a: Area) -> dict:
        mine = [v for v in visits if v.school_id in a.ids]
        m = len(a.ids & set(missing))
        sc = _avg([v.data["observation_score"] for v in mine if v.data.get("observation_score")])
        return {"schools": len(a.ids), "visited": _share(len(a.ids & visited), len(a.ids)), "visits": len(mine), "last": _last(mine),
                "score": sc or "-", "missing": ("Yes" if m else "No") if a.level == "school" else m,
                "status": _visit_status(_pct(len(a.ids & visited), len(a.ids)), sc, m / len(a.ids))}
    out["table"] = area_table(ctx, "BRP visits by block", [
        ("schools", "Schools"), ("visited", "Visited (30 days)"), ("visits", "Visits"), ("last", "Last visit"),
        ("score", "Observation score"), ("missing", "Materials missing"), ("status", "Status")], row)

    items: list[FollowUp] = []
    for sid in low:
        items.append((sid, "bad", f"Observation score {scores[sid]} of 4 at the last visit", latest.get(sid)))
    for sid, v in missing.items():
        what = v.data.get("materials_missing")
        items.append((sid, "warn", f"Missing materials: {what}" if what else "Missing PBL materials", v))
    for s in ctx.schools:
        if s.id not in visited:
            items.append((s.id, "warn", "No BRP visit in 30 days" if s.id in latest else "No BRP visit in this period", latest.get(s.id)))
    out["attention"] = follow_up(ctx, items)
    return {"card_key": "pbl.brp_coverage", "text": "of PBL schools had a BRP visit in the last 30 days.",
            "note": f"{plural(len(low), 'school')} scored 2 or lower at the latest observation." if low
            else "No school scored below 3 at its latest observation."}


# ---------------------------------------------------------------- PBL: Assessments


@view("pbl.assessments")
def pbl_assessments(ctx: Ctx, out: dict) -> dict:
    subs = ctx.by("pbl_assessment")
    assessed = _schools_with(subs)
    latest = _latest_per(subs, lambda s: s.school_id)
    students = sum(s.data.get("students_assessed") or 0 for s in subs)
    below = sum(s.data.get("students_below_40") or 0 for s in subs)
    score = weighted_avg("average_score_pct", "students_assessed")(subs)
    share_below = _pct(below, students)
    covered = _pct(len(assessed), len(ctx.schools))

    out["cards"] = [
        card("pbl.assessment_score", "Average assessment score", score, _pct_text(score), "weighted by students assessed",
             _status(score or 0, 60, 45)),
        card("pbl.assessments", "Assessments recorded", len(subs), f"{len(subs):,}", "in selected period"),
        card("pbl.schools_assessed", "Schools with an assessment", len(assessed), f"{len(assessed):,} of {len(ctx.schools):,}",
             f"{covered:.0f}% of PBL schools", _status(covered, 70, 45)),
        card("pbl.students_assessed", "Students assessed", students, f"{students:,}", "counted per assessment"),
        card("pbl.below_40", "Students below 40%", share_below, f"{share_below:.0f}%" if students else "-", f"{below:,} students",
             "bad" if share_below > 35 else "warn" if share_below > 20 else "good"),
    ]
    grades = ("6", "7", "8")

    def cell(grade: str, subject: str) -> float:
        return weighted_avg("average_score_pct", "students_assessed")(
            [s for s in subs if str(s.data.get("grade")) == grade and s.data.get("subject") == subject]) or 0
    out["charts"] += [
        {"key": "assess.by_grade", "type": "bar", "title": "Average score by grade and subject", "subtitle": "Selected period (%)",
         "x": [f"Grade {g}" for g in grades],
         "series": [{"name": "Science", "data": [cell(g, "science") for g in grades]}, {"name": "Maths", "data": [cell(g, "maths") for g in grades]}]},
        line_chart("assess.by_month", "Average score by month", "Weighted by students assessed (%)", subs,
                   [("Average score", weighted_avg("average_score_pct", "students_assessed"))]),
    ]

    def row(a: Area) -> dict:
        mine = [s for s in subs if s.school_id in a.ids]
        sc = weighted_avg("average_score_pct", "students_assessed")(mine)
        n = sum(s.data.get("students_assessed") or 0 for s in mine)
        return {"schools": len(a.ids), "assessed": _share(len(a.ids & assessed), len(a.ids)), "students": n,
                "score": _pct_text(sc), "below": _pct_text(_pct(sum(s.data.get("students_below_40") or 0 for s in mine), n) if n else None),
                "last": _last(mine), "status": "No assessment" if sc is None else "On track" if sc >= 60 else "Watch" if sc >= 45 else "Needs support"}
    out["table"] = area_table(ctx, "Assessments by block", [
        ("schools", "Schools"), ("assessed", "Assessed"), ("students", "Students assessed"), ("score", "Average score"),
        ("below", "Below 40%"), ("last", "Latest"), ("status", "Status")], row)

    subject_def = field_def(ctx, "pbl_assessment", "subject")
    items: list[FollowUp] = []
    for sid, s in latest.items():
        avg, n, b = s.data.get("average_score_pct"), s.data.get("students_assessed") or 0, s.data.get("students_below_40") or 0
        what = f"Grade {s.data.get('grade')} {flow_engine.option_text(subject_def, s.data.get('subject'), 'en').lower()}"
        if avg is not None and avg < 40:
            items.append((sid, "bad", f"Average {avg:.0f}% in {what}", s))
        elif n and b / n > 0.5:
            items.append((sid, "warn", f"{b} of {n} students below 40% in {what}", s))
    out["attention"] = follow_up(ctx, items)
    return {"card_key": "pbl.assessment_score", "text": "average score in PBL project assessments this period.",
            "note": f"{share_below:.0f}% of the {students:,} students assessed scored below 40%." if students
            else "No assessments have been recorded in this period."}


# ---------------------------------------------------------------- Improvement projects (MIP), shared module


def _mip_follow_up(ctx: Ctx) -> dict:
    project_def = field_def(ctx, "mip_progress_update", "project")
    items: list[FollowUp] = []
    for (sid, project), s in _mip_latest(ctx).items():
        if s.data.get("blocker"):
            items.append((sid, "warn", f"{flow_engine.option_text(project_def, project, 'en')}: {s.data['blocker']}", s))
    return follow_up(ctx, items, "Projects that are stuck")


@view("mip")
def mip_module(ctx: Ctx, out: dict) -> None:
    out["cards"] = [METRICS[c](ctx) for c in ("mip.schools_with_projects", "mip.updates", "mip.in_progress", "mip.submitted", "mip.avg_progress")]
    out["table"] = TABLES["mip.blocks"](ctx)
    _mip_extras(ctx, out)
    out["alerts"] = []  # the stuck projects are listed by name instead
    out["charts"].append(line_chart("mip.progress_by_month", "Average progress by month", "Tasks complete in each update (%)",
                                    ctx.by("mip_progress_update"), [("Average progress", avg_of("percent_complete"))]))
    out["attention"] = _mip_follow_up(ctx)
    return None  # the shared MIP headline


@view("mip.districts")
def mip_districts(ctx: Ctx, out: dict) -> dict:
    updates = ctx.by("mip_progress_update")
    latest = _mip_latest(ctx)
    tpl = ctx.templates.get("mip_progress_update")
    out["templates"] = [{"code": tpl.code, "name": tpl.name, "roles": tpl.roles}] if tpl else []
    out["latest"] = latest_rows(ctx, updates, limit=20)

    groups: dict[str, list] = defaultdict(list)
    for s in ctx.schools:
        groups[s.district_code].append(s)
    rows, progress = [], {}
    for code, schools in sorted(groups.items()):
        ids = {s.id for s in schools}
        mine = [s for (sid, _), s in latest.items() if sid in ids]
        statuses = Counter(s.data.get("status") for s in mine)
        prog = _avg([s.data["percent_complete"] for s in mine if s.data.get("percent_complete") is not None])
        name = ctx.geo_names.get(code, code)
        progress[name] = prog or 0
        rows.append({"area": name, "area_code": code, "level": "district", "state": ctx.geo_names.get(schools[0].state_code, ""),
                     "schools": len(ids), "with_project": _share(len({s.school_id for s in mine}), len(ids)),
                     "updates": sum(1 for u in updates if u.school_id in ids), "submitted": statuses["submitted"],
                     "progress": _pct_text(prog), "last": _last([u for u in updates if u.school_id in ids])})
    out["table"] = {"title": "Districts at a glance", "level": "district", "rows": rows, "columns": [
        {"key": "area", "label": "District"}, {"key": "state", "label": "State"}, {"key": "schools", "label": "Schools"},
        {"key": "with_project", "label": "With a project"}, {"key": "updates", "label": "Updates"},
        {"key": "submitted", "label": "Submitted"}, {"key": "progress", "label": "Avg. progress"}, {"key": "last", "label": "Latest update"}]}
    states = len({s.state_code for s in ctx.schools})
    out["cards"] = [card("mip.districts", "Districts", len(groups), f"{len(groups):,}", f"in {plural(states, 'state')}")] + [
        METRICS[c](ctx) for c in ("mip.schools_with_projects", "mip.updates", "mip.submitted", "mip.avg_progress")]
    names = [r["area"] for r in rows]
    out["charts"] += [
        {"key": "mip.status_by_district", "type": "stacked", "title": "Project status by district", "subtitle": "Latest status per school and project",
         "x": names, "series": [{"name": st.replace("_", " ").capitalize(),
                                 "data": [sum(1 for (sid, _), s in latest.items() if ctx.school(sid) and ctx.school(sid).district_code == r["area_code"]
                                              and s.data.get("status") == st) for r in rows]}
                                for st in ("started", "in_progress", "submitted")]},
        monthly_bars(ctx, "mip.updates_by_month", "Project updates by month", "All districts", updates, [("Updates", lambda s: True)]),
    ]
    out["attention"] = _mip_follow_up(ctx)
    best = max(progress, key=progress.get) if progress else ""
    return {"card_key": "mip.districts",
            "text": f"{'district has' if len(groups) == 1 else 'districts have'} schools running improvement projects.",
            "note": f"{best} has the highest average progress, at {progress[best]:.0f}%." if len(progress) > 1 and progress[best]
            else (f"{_join(names)}." if names else "")}
