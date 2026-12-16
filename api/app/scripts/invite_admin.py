"""Invite an admin from the command line: how the first admin gets in.

    python -m app.scripts.invite_admin --name "Asha Rao" --phone 98450 12345
    docker compose exec api python -m app.scripts.invite_admin --name "Asha Rao" --phone 9845012345

Prints a link to open on that person's phone; it works for INVITE_DAYS. Admins invite programme
leads from the Team page; leads invite their own teams.
"""
from __future__ import annotations

import argparse
import os
from datetime import timedelta

from sqlalchemy import select

from app.business_logic import audit
from app.business_logic.team import now
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.pins import PinError, new_token, normalise_phone
from app.models import Invite, Programme, User


def invite_admin(name: str, phone_raw: str) -> str:
    """-> the link's path, /join/<token>."""
    name = " ".join(name.split())
    if not name:
        raise SystemExit("Give the person's name with --name")
    try:
        phone = normalise_phone(phone_raw)
    except PinError as e:
        raise SystemExit(str(e)) from e
    with SessionLocal() as db:
        existing = db.scalars(select(User).where(User.phone == phone)).first()
        if existing is not None and existing.role != "admin":
            raise SystemExit(f"{phone} already belongs to {existing.name} ({existing.role}).")
        token, hashed = new_token()
        inv = Invite(token_hash=hashed, kind="join", name=name, phone=phone, role="admin", scope_level="all",
                     scope_code="", language="en", programmes=list(db.scalars(select(Programme.code))),
                     invited_by=None, user_id=existing.id if existing else None,
                     expires_at=now() + timedelta(days=get_settings().invite_days))
        db.add(inv)
        db.flush()
        audit.record(db, None, "invite", "invite", inv.id, role="admin", via="command line")
        db.commit()
    return f"/join/{token}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True)
    ap.add_argument("--phone", required=True, nargs="+", help="a 10-digit Indian mobile number")
    a = ap.parse_args()
    path = invite_admin(a.name, " ".join(a.phone))
    site = os.environ.get("AWAAZ_PUBLIC_URL", "http://localhost:3000").rstrip("/")
    print(f"Open this on {a.name}'s phone within {get_settings().invite_days} days to set a PIN:\n{site}{path}")
