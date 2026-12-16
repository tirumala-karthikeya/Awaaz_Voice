"""Ask your data. See app.business_logic.ask: the AI only picks which measure answers a question."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.business_logic import ask, audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.ratelimit import asks
from app.core.security import current_user
from app.models import User
from app.services.errors import ProviderError, ProviderNotConfigured
from app.services.openrouter import OpenRouterClient

router = APIRouter(tags=["ask"])


class PlanIn(BaseModel):
    measure: str = Field(max_length=120)
    order: str = "none"
    period: str = "90d"
    area: str = Field(default="", max_length=120)


class AskIn(BaseModel):
    programme: str = Field(max_length=40)
    question: str = Field(default="", max_length=ask.MAX_QUESTION)
    plan: PlanIn | None = None      # a suggested question's plan: answered without the AI
    period: str = "90d"             # used when a typed question names no period
    to: date | None = None          # last day of the period (default today)


def _guard(fn):
    try:
        return fn()
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e


@router.get("/ask/suggestions")
def get_suggestions(programme: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"ai": bool(get_settings().openrouter_api_key),
            "suggestions": _guard(lambda: ask.suggestions(db, user, programme))}


@router.post("/ask")
def post_ask(body: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    question = " ".join(body.question.split())
    if body.plan is not None:
        result = _guard(lambda: ask.answer(db, user, body.programme, body.plan.model_dump(), question, ai=False, today=body.to))
    else:
        if not question:
            raise HTTPException(422, "Type a question, or choose one of the suggested questions.")
        if not get_settings().openrouter_api_key:
            raise HTTPException(503, "Typed questions need the AI service, which is not set up on this server. "
                                     "The suggested questions work without it.")
        asks.check(f"user:{user.id}")
        client = OpenRouterClient()
        default = body.period if body.period in ask.PERIODS else "90d"
        try:
            result = ask.ask_question(db, user, body.programme, question, lambda m, s: client.chat_json(m, s), default,
                                      body.to)
        except PermissionError as e:
            raise HTTPException(403, str(e)) from e
        except (ProviderError, ProviderNotConfigured, ValueError) as e:
            raise HTTPException(502, "The AI service did not answer. Try again in a moment, or use a suggested question.") from e
    # The question itself is not stored: only which measure answered it.
    audit.record(db, user.id, "ask", "programme", body.programme, measure=result["plan"].get("measure", ""), ai=result["ai"])
    db.commit()
    return result
