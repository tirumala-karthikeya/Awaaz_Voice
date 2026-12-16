"""Programme summaries drafted from the dashboard figures. See app.business_logic.summaries."""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business_logic import ask, audit, summaries
from app.business_logic.scoping import GeoFilter, user_programmes
from app.core.config import get_settings
from app.core.db import get_db
from app.core.ratelimit import summary_drafts
from app.core.security import current_user
from app.models import Summary, User
from app.models.people import VIEWER_ROLES
from app.services.errors import ProviderError, ProviderNotConfigured
from app.services.openrouter import OpenRouterClient

router = APIRouter(tags=["summaries"])


class SummaryIn(BaseModel):
    programme: str = Field(max_length=40)
    period: str = "last_month"
    area: str = Field(default="", max_length=120)    # a block or cluster name in the person's area
    to: date | None = None


class SectionEdit(BaseModel):
    key: str = Field(max_length=60)
    body: str = Field(max_length=summaries.MAX_BODY)


class SummaryEdit(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    sections: list[SectionEdit] | None = None


def out(s: Summary, full: bool = True) -> dict:
    base = {"id": s.id, "title": s.title, "programme": s.programme_code, "area": s.area_name,
            "period": {"from": s.period_from.isoformat(), "to": s.period_to.isoformat()},
            "writer": s.writer, "status": s.status, "sample_data": s.sample_data,
            "checked_at": s.checked_at.isoformat() if s.checked_at else None,
            "created_at": s.created_at.isoformat() if s.created_at else None}
    return {**base, "sections": s.sections, "model": s.model} if full else base


def _mine(db: Session, user: User, summary_id: int) -> Summary:
    s = db.get(Summary, summary_id)
    if s is None or s.user_id != user.id:
        raise HTTPException(404, "No such summary.")
    return s


@router.post("/summaries", status_code=201)
def create(body: SummaryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role not in VIEWER_ROLES:
        raise HTTPException(403, "Summaries are for CRPs, BRPs and programme teams.")
    if body.period not in ask.PERIODS:
        raise HTTPException(422, f"period must be one of {', '.join(ask.PERIODS)}")
    prog = next((p for p in user_programmes(db, user) if p.code == body.programme), None)
    if prog is None:
        raise HTTPException(403, f"no access to programme {body.programme!r}")
    area = ask.areas_in_scope(db, user, body.programme).get(body.area) if body.area else None
    if body.area and area is None:
        raise HTTPException(422, f"{body.area!r} is not in your area.")
    geo = GeoFilter(**{area[0]: area[1]}) if area else GeoFilter()
    summary_drafts.check(f"user:{user.id}")

    start, end = ask.period_range(body.period, body.to)
    sections, sample = summaries.gather(db, user, body.programme, start, end, geo)
    # With no area chosen, a BRP or CRP's whole area still has a name worth putting on the title.
    area_label = body.area or ask.scope_name(db, user, body.programme)
    context = summaries.context_for(prog.name, area_label, start, end, sample)
    s = get_settings()
    llm, model = None, ""
    if s.openrouter_api_key:
        client = OpenRouterClient()
        model = s.model_report
        llm = lambda m, schema: client.chat_json(m, schema, model=model)  # noqa: E731
    try:
        written, writer = summaries.write(sections, context, llm)
    except (ProviderError, ProviderNotConfigured, ValueError):
        written, writer = summaries.write(sections, context, None)
        for sec in written:
            sec["note"] = "The AI service did not answer, so this section is written from the figures."
    row = Summary(user_id=user.id, programme_code=body.programme, area_level=area[0] if area else "",
                  area_code=area[1] if area else "", area_name=body.area, period_from=start, period_to=end,
                  title=summaries.title_for(prog.name, area_label, start, end),
                  sections=[{**sec, "edited": False} for sec in written], writer=writer,
                  model=model if writer == "ai" else "", sample_data=sample)
    db.add(row)
    db.flush()
    audit.record(db, user.id, "summary.create", "summary", row.id, programme=body.programme, writer=writer)
    db.commit()
    db.refresh(row)
    return out(row)


@router.get("/summaries")
def list_mine(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Summary).where(Summary.user_id == user.id).order_by(Summary.id.desc()).limit(100))
    return [out(r, full=False) for r in rows]


@router.get("/summaries/{summary_id}")
def get_one(summary_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return out(_mine(db, user, summary_id))


@router.patch("/summaries/{summary_id}")
def edit(summary_id: int, body: SummaryEdit, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _mine(db, user, summary_id)
    if s.status != "draft":
        raise HTTPException(409, "This summary is marked as checked. Choose Edit again to change it.")
    if body.title is not None:
        s.title = body.title.strip()
    if body.sections:
        bodies = {e.key: e.body.strip() for e in body.sections}
        unknown = set(bodies) - {sec["key"] for sec in s.sections}
        if unknown:
            raise HTTPException(422, f"Unknown section: {', '.join(sorted(unknown))}")
        s.sections = [{**sec, "body": bodies[sec["key"]], "edited": True} if sec["key"] in bodies and bodies[sec["key"]] != sec["body"]
                      else sec for sec in s.sections]
    audit.record(db, user.id, "summary.edit", "summary", s.id)
    db.commit()
    db.refresh(s)
    return out(s)


@router.post("/summaries/{summary_id}/check")
def mark_checked(summary_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _mine(db, user, summary_id)
    s.status, s.checked_at = "checked", datetime.now(timezone.utc)
    audit.record(db, user.id, "summary.check", "summary", s.id)
    db.commit()
    db.refresh(s)
    return out(s)


@router.post("/summaries/{summary_id}/reopen")
def reopen(summary_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _mine(db, user, summary_id)
    s.status, s.checked_at = "draft", None
    audit.record(db, user.id, "summary.reopen", "summary", s.id)
    db.commit()
    db.refresh(s)
    return out(s)


@router.delete("/summaries/{summary_id}", status_code=204)
def delete(summary_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _mine(db, user, summary_id)
    db.delete(s)
    audit.record(db, user.id, "summary.delete", "summary", summary_id)
    db.commit()
    return Response(status_code=204)


@router.get("/summaries/{summary_id}/markdown")
def markdown(summary_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _mine(db, user, summary_id)
    who = "Drafted by AI from the dashboard figures" if s.writer == "ai" else "Written from the dashboard figures"
    status = f"checked on {s.checked_at:%d %b %Y}" if s.checked_at else "not yet checked by a person"
    footer = f"{who}; {status}." + (" Sample data: these are not real schools or people." if s.sample_data else "")
    text = summaries.to_markdown(s.title, s.sections, footer)
    return Response(text, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="awaaz-summary-{s.id}.md"'})
