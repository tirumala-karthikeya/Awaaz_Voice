"""Templates, schools to report on, the question flow, and saving reports.

Phase 1 doors: Form (this file) and the text version of the AI flow
(POST /flow/{code}/turn), which the LiveKit voice agent reuses in Phase 2.
"""
import re
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business_logic import audit, confirm, extraction, flow_engine, recordings, review
from app.business_logic.scoping import can_report_on, scoped_schools, templates_for, user_programmes
from app.core.config import get_settings
from app.core.db import get_db
from app.core.ratelimit import ai_turns
from app.core.security import current_user
from app.models import CHANNELS, REVIEW_DECISIONS, GeoUnit, School, Submission, SubmissionReview, Template, User
from app.services.errors import ProviderError, ProviderNotConfigured

router = APIRouter(tags=["reports"])


def template_out(tpl: Template, lang: str) -> dict:
    return {
        "code": tpl.code, "name": tpl.name, "version": tpl.version, "programmes": tpl.programmes, "view": tpl.view,
        "roles": tpl.roles, "channels": tpl.channels, "description": tpl.description,
        "opening": flow_engine.opening_question(as_dict(tpl), lang),
        "fields": [{**f, "label_text": flow_engine.t(f.get("label"), lang), "ask_text": flow_engine.t(f.get("ask"), lang),
                    **({"option_texts": {str(o): flow_engine.option_text(f, o, lang) for o in f["options"]}}
                       if f.get("options") else {})}
                   for f in tpl.fields],
    }


def as_dict(tpl: Template) -> dict:
    return {"code": tpl.code, "name": tpl.name, "fields": tpl.fields, "flow": tpl.flow}


@router.get("/templates")
def list_templates(programme: str | None = None, view: str | None = None, lang: str | None = None,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Templates this user may fill, optionally for one programme / view."""
    return [template_out(t, lang or user.language) for t in templates_for(db, user, programme, view)]


@router.get("/templates/senders")
def template_senders(programme: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Who sends each report type in a programme: for someone whose own role sends none of them.

    With demo sign-in on, also the demo people who can, so a demo can switch to one of them.
    """
    if programme not in {p.code for p in user_programmes(db, user)}:
        raise HTTPException(403, f"no access to programme {programme!r}")
    tpls = [t for t in db.scalars(select(Template).order_by(Template.code)) if programme in t.programmes]
    try_as = []
    if get_settings().demo_login:
        roles = {r for t in tpls for r in t.roles}
        for u in db.scalars(select(User).where(User.is_demo_login.is_(True)).order_by(User.id)):
            if u.id != user.id and u.role in roles and programme in {p.code for p in user_programmes(db, u)}:
                try_as.append({"id": u.id, "label": u.demo_label, "role": u.role})
    return {"report_types": [{"name": t.name, "roles": list(t.roles)} for t in tpls], "try_as": try_as}


@router.get("/templates/{code}")
def get_template(code: str, lang: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    tpl = _template_for_user(db, user, code)
    return template_out(tpl, lang or user.language)


@router.get("/schools")
def my_schools(programme: str, q: str = "", limit: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)):
    names = {g.code: g.name for g in db.scalars(select(GeoUnit))}
    schools = scoped_schools(db, user, [programme])
    if q:
        schools = [s for s in schools if q.lower() in s.name.lower() or q.lower() in s.imis_code.lower()]
    return [{"id": s.id, "imis_code": s.imis_code, "name": s.name, "block": names.get(s.block_code, s.block_code),
             "cluster": names.get(s.cluster_code, s.cluster_code)} for s in schools[:limit]]


class FlowTurn(BaseModel):
    data: dict = Field(default_factory=dict, description="Values collected so far")
    utterance: str | None = Field(None, description="What the user just said (transcript); extracted with the LLM")
    language: str | None = None


@router.post("/flow/{code}/turn")
def flow_turn(code: str, body: FlowTurn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """One turn of the AI call, in text.

    Start with empty data and no utterance -> returns the opening question.
    Send what the user said -> fields are extracted, checked, and the next
    missing question (or the read-back) comes back.
    """
    tpl = _template_for_user(db, user, code)
    lang = body.language or user.language
    data = flow_engine.apply_defaults(as_dict(tpl), body.data)
    before = flow_engine.evaluate(as_dict(tpl), data, lang)
    confirmed = False
    if body.utterance:
        ai_turns.check(f"user:{user.id}")
        if len(body.utterance) > 4000:
            raise HTTPException(413, "That message is too long. Keep each turn under 4,000 characters.")
        try:
            # before.next_field is the question this answers
            data = extraction.extract(as_dict(tpl), body.utterance, lang, known=data, asked=before.next_field)
        except ProviderNotConfigured as e:
            raise HTTPException(503, f"AI is not configured: {e}") from e
        except (ProviderError, ValueError) as e:
            raise HTTPException(502, f"AI extraction failed: {e}") from e
    state = flow_engine.evaluate(as_dict(tpl), data, lang)
    # A yes to the read-back: the page sends the report as it was read out.
    if body.utterance and before.complete and confirm.confirms(body.utterance, state.data != before.data):
        state, confirmed = before, True
    out = {**state.as_dict(), "confirmed": confirmed}
    if not body.utterance and not body.data:
        out["next_question"] = flow_engine.opening_question(as_dict(tpl), lang)
        out["next_field"] = None
    return out


class SubmissionIn(BaseModel):
    template_code: str
    programme_code: str
    school_id: int
    data: dict
    channel: str = "form"
    language: str | None = None
    transcript: str = ""
    recording_id: int | None = None  # the voice note's audio, from POST /voice-notes/read


@router.post("/submissions", status_code=201)
def create_submission(body: SubmissionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    tpl = _template_for_user(db, user, body.template_code)
    if body.programme_code not in tpl.programmes:
        raise HTTPException(422, f"Template {tpl.code} is not part of programme {body.programme_code}")
    if body.channel not in CHANNELS:
        raise HTTPException(422, f"channel must be one of {CHANNELS}")
    if not can_report_on(db, user, body.school_id, body.programme_code):
        raise HTTPException(403, "You cannot report on this school")
    lang = body.language or user.language
    state = flow_engine.evaluate(as_dict(tpl), flow_engine.apply_defaults(as_dict(tpl), body.data), lang)
    if not state.complete:
        raise HTTPException(422, {"message": "Report is incomplete", "errors": state.errors, "missing": state.missing})
    report_date = _report_date(state.data)
    # Typed forms are saved directly; anything the AI filled waits for a human check.
    status = "submitted" if body.channel == "form" else "needs_review"
    sub = Submission(template_code=tpl.code, programme_code=body.programme_code, view=tpl.view, school_id=body.school_id,
                     user_id=user.id, channel=body.channel, language=lang, status=status, report_date=report_date,
                     data=state.data, transcript=extraction.mask_phones(body.transcript))
    db.add(sub)
    db.flush()
    # A voice note that is gone (too old, or not theirs) is not an error: the report still counts.
    kept = body.channel == "voice" and recordings.attach(db, user, body.recording_id, sub)
    audit.record(db, user.id, "submission.create", "submission", sub.id, template=tpl.code, channel=body.channel,
                 recording=kept)
    db.commit()
    return {"id": sub.id, "status": sub.status, "report_date": report_date.isoformat(), "data": sub.data}


@router.get("/submissions")
def list_submissions(programme: str | None = None, mine: bool = True, status: str | None = None, limit: int = 30,
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Your own reports (mine=true), or reports from schools you can see (mine=false)."""
    if mine:
        stmt = select(Submission).where(Submission.user_id == user.id)
        if programme:
            stmt = stmt.where(Submission.programme_code == programme)
    else:
        stmt = review.area_submissions_stmt(db, user, programme)
    if status:
        stmt = stmt.where(Submission.status == status)
    stmt = stmt.order_by(Submission.created_at.desc(), Submission.id.desc()).limit(max(1, min(limit, 200)))
    subs = list(db.scalars(stmt))
    return [_row(db, s) for s in subs]


def _row(db: Session, s: Submission) -> dict:
    school = db.get(School, s.school_id)
    reporter = db.get(User, s.user_id)
    tpl = db.get(Template, s.template_code)
    block = db.get(GeoUnit, school.block_code) if school else None
    return {"id": s.id, "template_code": s.template_code, "template": tpl.name if tpl else s.template_code,
            "programme_code": s.programme_code, "school": school.name if school else "",
            "block": block.name if block else "", "role": reporter.role if reporter else "",
            "channel": s.channel, "language": s.language, "status": s.status,
            "report_date": s.report_date.isoformat(), "created_at": s.created_at.isoformat() if s.created_at else None,
            "data": s.data}


@router.get("/submissions/{sub_id}")
def get_submission(sub_id: int, lang: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """One report with its questions (in the viewer's language), transcript and review history."""
    sub = db.get(Submission, sub_id)
    if sub is None or not review.can_see(db, user, sub):
        raise HTTPException(404, "Report not found")
    tpl = db.get(Template, sub.template_code)
    reporter = db.get(User, sub.user_id)
    history = []
    for r in db.scalars(select(SubmissionReview).where(SubmissionReview.submission_id == sub.id).order_by(SubmissionReview.id)):
        who = db.get(User, r.reviewer_id)
        history.append({"decision": r.decision, "note": r.note, "changes": r.changes,
                        "at": r.created_at.isoformat() if r.created_at else None,
                        "by": who.name if who else "", "by_role": who.role if who else ""})
    rec = recordings.for_submission(db, sub)
    recording = ({"seconds": rec.seconds, "kept_until": recordings.kept_until(rec).date().isoformat()} if rec else None)
    return {**_row(db, sub), "transcript": sub.transcript, "is_sample": sub.is_sample, "recording": recording,
            "reporter": reporter.name if reporter else "", "mine": sub.user_id == user.id,
            "can_review": sub.status == "needs_review" and review.can_review(db, user, sub),
            "template_detail": template_out(tpl, lang or user.language) if tpl else None, "reviews": history}


@router.get("/submissions/{sub_id}/recording")
def get_recording(sub_id: int, range_: str | None = Header(None, alias="Range"), user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """The voice note behind a report, for anyone who can see the report. Each listen is in the audit log.

    Answers byte ranges, so the browser's player knows the length and can skip around."""
    sub = db.get(Submission, sub_id)
    if sub is None or not review.can_see(db, user, sub):
        raise HTTPException(404, "Report not found")
    rec = recordings.for_submission(db, sub)
    if rec is None:
        raise HTTPException(404, "This report has no voice note, or it has been deleted.")
    size = len(rec.audio)
    headers = {"Cache-Control": "private, no-store", "Content-Disposition": "inline", "Accept-Ranges": "bytes"}
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (range_ or "").strip())
    if m and (m[1] or m[2]):
        start, end = (int(m[1]), int(m[2] or size - 1)) if m[1] else (max(0, size - int(m[2])), size - 1)
        if start >= size or start > end:
            raise HTTPException(416, "Range not satisfiable", headers={"Content-Range": f"bytes */{size}"})
        end = min(end, size - 1)
        if start == 0:  # a player asks for the start once per listen; later ranges are seeking
            audit.record(db, user.id, "submission.listen", "submission", sub.id)
            db.commit()
        return Response(content=rec.audio[start:end + 1], status_code=206, media_type=rec.mime,
                        headers={**headers, "Content-Range": f"bytes {start}-{end}/{size}"})
    audit.record(db, user.id, "submission.listen", "submission", sub.id)
    db.commit()
    return Response(content=rec.audio, media_type=rec.mime, headers=headers)


class ReviewIn(BaseModel):
    decision: str
    data: dict | None = Field(None, description="Corrected answers; omit to approve as sent")
    note: str = Field("", max_length=1000)


@router.post("/submissions/{sub_id}/review")
def review_submission(sub_id: int, body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Approve (optionally with corrections) or reject a report that is waiting for review."""
    sub = db.get(Submission, sub_id)
    if sub is None or not review.can_see(db, user, sub):
        raise HTTPException(404, "Report not found")
    if body.decision not in REVIEW_DECISIONS:
        raise HTTPException(422, f"decision must be one of {REVIEW_DECISIONS}")
    if not review.can_review(db, user, sub):
        raise HTTPException(403, "You cannot review this report. Reports are checked by someone else in the area.")
    if sub.status != "needs_review":
        raise HTTPException(409, "This report has already been reviewed.")
    before = dict(sub.data)
    if body.decision == "reject":
        if not body.note.strip():
            raise HTTPException(422, "Say why the report is rejected, so the sender can fix it.")
        sub.status = "rejected"
        changes = {}
    else:
        tpl = db.get(Template, sub.template_code)
        new_data = body.data if body.data is not None else before
        state = flow_engine.evaluate(as_dict(tpl), new_data, sub.language)
        if not state.complete:
            raise HTTPException(422, {"message": "Report is incomplete", "errors": state.errors, "missing": state.missing})
        sub.data = state.data
        sub.report_date = _report_date(state.data)
        sub.status = "approved"
        changes = review.changes_between(before, state.data)
    db.add(SubmissionReview(submission_id=sub.id, reviewer_id=user.id, decision=body.decision,
                            note=body.note.strip(), changes=changes))
    audit.record(db, user.id, f"submission.{body.decision}", "submission", sub.id, changed=sorted(changes))
    db.commit()
    return {"id": sub.id, "status": sub.status, "changes": changes}


def _template_for_user(db: Session, user: User, code: str) -> Template:
    for tpl in templates_for(db, user):
        if tpl.code == code:
            return tpl
    raise HTTPException(404, "Template not found or not available for your role")


def _report_date(data: dict) -> date:
    for key in ("visit_date", "session_date"):
        if data.get(key):
            return date.fromisoformat(data[key])
    if data.get("month"):
        today = date.today()
        return today if data["month"] == today.strftime("%Y-%m") else date.fromisoformat(data["month"] + "-01")
    return date.today()
