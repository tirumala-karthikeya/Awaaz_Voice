from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business_logic import dashboard
from app.business_logic.scoping import GeoFilter, scoped_schools, user_programmes
from app.core.db import get_db
from app.core.security import current_user
from app.models import GeoUnit, User

router = APIRouter(tags=["programmes"])


@router.get("/programmes")
def programme_nav(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Two-level navigation for this user.

    Level 1: programmes (plus "All programmes" when the user is in more than one).
    Level 2: the views inside each programme.
    A user in a single programme gets no level-1 tabs (show_programme_tabs=false).
    """
    progs = user_programmes(db, user)
    items = [{"code": p.code, "name": p.name, "status": p.status, "description": p.description,
              "views": [{"code": v["code"], "name": v["name"], "kind": v["kind"]} for v in p.views]} for p in progs]
    if len(progs) > 1:
        items.insert(0, {"code": dashboard.ALL, "name": "All programmes", "status": "active", "description": "",
                         "views": [{"code": "overview", "name": "Overview", "kind": "overview"}]})
    return {"show_programme_tabs": len(progs) > 1, "programmes": items}


@router.get("/geography")
def geography(programme: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Filter options (states / districts / blocks / clusters) inside the user's own scope."""
    codes = None if programme in (None, dashboard.ALL) else [programme]
    schools = scoped_schools(db, user, codes)
    names = {g.code: g.name for g in db.scalars(select(GeoUnit))}

    def opts(attr: str) -> list[dict]:
        return [{"code": c, "name": names.get(c, c)} for c in sorted({getattr(s, attr) for s in schools})]

    clusters = sorted({(s.cluster_code, s.block_code) for s in schools})
    return {"states": opts("state_code"), "districts": opts("district_code"), "blocks": opts("block_code"),
            "clusters": [{"code": c, "name": names.get(c, c), "block": b} for c, b in clusters]}


@router.get("/dashboard/{programme}/{view}")
def get_dashboard(
    programme: str,
    view: str,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    state: str | None = None,
    district: str | None = None,
    block: str | None = None,
    cluster: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    end = end or date.today()
    start = start or end - timedelta(days=89)
    if start > end:
        raise HTTPException(422, "'from' must be before 'to'")
    try:
        return dashboard.build(db, user, programme, view, start, end,
                               GeoFilter(state=state, district=district, block=block, cluster=cluster))
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
