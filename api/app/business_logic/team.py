"""Teams: who can invite whom, into which programme and area, and signing in with phone + PIN.

  admin           invites anyone, into any programme, for any area
  programme_lead  invites BRPs, CRPs, head teachers and teachers into their own programmes,
                  for areas inside their own area

An invite is a link (the lead shares it, often on WhatsApp). Opening it, the person sets a PIN;
from then on they sign in with their phone number and that PIN. A forgotten PIN is a new link
from the lead. Only a hash of each link's token is stored.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business_logic import audit
from app.business_logic.scoping import user_programmes
from app.core.config import get_settings
from app.core.pins import (
    PinError,
    check_pin,
    hash_pin,
    new_token,
    normalise_phone,
    token_hash,
    verify_pin,
)
from app.models import (
    GeoUnit,
    Invite,
    Programme,
    ProgrammeSchool,
    School,
    User,
    UserProgramme,
)

FIELD_ROLES = ("brp", "crp", "head_teacher", "teacher")
INVITES: dict[str, tuple[str, ...]] = {
    "admin": ("programme_lead", "leadership", "admin", *FIELD_ROLES),
    "programme_lead": FIELD_ROLES,
}
# The area each role looks after; the first level is the usual one.
ROLE_LEVELS: dict[str, tuple[str, ...]] = {
    "teacher": ("school",), "head_teacher": ("school",), "crp": ("cluster",), "brp": ("block",),
    "programme_lead": ("state", "district"), "leadership": ("all",), "admin": ("all",),
}
LEVELS = ("all", "state", "district", "block", "cluster", "school")
LANGUAGES = ("en", "hi", "kn", "te")
MAX_TRIES, LOCK_MINUTES = 5, 15


class TeamError(Exception):
    """A request the person can fix; the message says how. status: the HTTP status to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    # SQLite hands back naive datetimes; they were written in UTC.
    return dt.replace(tzinfo=UTC) if dt is not None and dt.tzinfo is None else dt


# ---------------------------------------------------------------- areas


@dataclass
class Place:
    level: str
    code: str
    name: str
    chain: dict[str, str]  # level -> code, from state down to this place

    def inside(self, level: str, code: str) -> bool:
        return level == "all" or self.chain.get(level) == code


def place(db: Session, level: str, code: str) -> Place | None:
    if level == "all":
        return Place("all", "", "All states", {})
    if level == "school":
        s = db.scalars(select(School).where(School.imis_code == code)).first()
        if s is None:
            return None
        chain = {lv: s.code_at(lv) for lv in ("state", "district", "block", "cluster", "school")}
        return Place("school", code, s.name, chain)
    unit = db.get(GeoUnit, code)
    if unit is None or unit.level != level:
        return None
    chain, u = {}, unit
    while u is not None:
        chain[u.level] = u.code
        u = db.get(GeoUnit, u.parent_code) if u.parent_code else None
    return Place(level, code, unit.name, chain)


def area_label(db: Session, level: str, code: str) -> str:
    p = place(db, level, code)
    return p.name if p else code


def _schools_in(level: str, code: str):
    stmt = select(School.id)
    return stmt if level == "all" else stmt.where(getattr(School, "imis_code" if level == "school" else f"{level}_code") == code)


def area_has_programme(db: Session, level: str, code: str, programme: str) -> bool:
    ids = _schools_in(level, code).subquery()
    return db.scalar(select(ProgrammeSchool.school_id).where(
        ProgrammeSchool.programme_code == programme, ProgrammeSchool.school_id.in_(select(ids))).limit(1)) is not None


# ---------------------------------------------------------------- who may do what


def can_manage(user: User) -> bool:
    return user.role in INVITES and user.active


def _manager_programmes(db: Session, manager: User) -> dict[str, Programme]:
    return {p.code: p for p in user_programmes(db, manager)}


def _require_manager(user: User) -> None:
    if not can_manage(user):
        raise TeamError("Only admins and programme leads manage teams", 403)


def manages_person(db: Session, manager: User, person: User) -> bool:
    if manager.role == "admin":
        return True
    if person.role not in INVITES.get(manager.role, ()):
        return False
    p = place(db, person.scope_level, person.scope_code)
    return p is not None and p.inside(manager.scope_level, manager.scope_code)


def options(db: Session, manager: User) -> dict:
    _require_manager(manager)
    return {
        "programmes": [{"code": p.code, "name": p.name} for p in _manager_programmes(db, manager).values()],
        "roles": [{"role": r, "levels": list(ROLE_LEVELS[r])} for r in INVITES[manager.role]],
        "languages": list(LANGUAGES),
        "invite_days": get_settings().invite_days,
    }


def areas(db: Session, manager: User, level: str, programme: str, q: str = "", limit: int = 50) -> list[dict]:
    """Places at a level inside the manager's area that have schools in the programme, for the invite form."""
    _require_manager(manager)
    if level not in LEVELS or level == "all":
        raise TeamError("Choose state, district, block, cluster or school")
    if programme not in _manager_programmes(db, manager):
        raise TeamError("You do not manage that programme", 403)
    in_programme = select(ProgrammeSchool.school_id).where(ProgrammeSchool.programme_code == programme)
    stmt = select(School).where(School.id.in_(in_programme))
    if manager.scope_level != "all":
        col = School.imis_code if manager.scope_level == "school" else getattr(School, f"{manager.scope_level}_code")
        stmt = stmt.where(col == manager.scope_code)
    schools = list(db.scalars(stmt))
    names = {g.code: g.name for g in db.scalars(select(GeoUnit))}
    seen: dict[str, dict] = {}
    for s in schools:
        code = s.code_at(level)
        if code in seen:
            continue
        name = s.name if level == "school" else names.get(code, code)
        parent = "" if level == "state" else names.get(s.cluster_code if level == "school" else s.code_at(_parent(level)), "")
        seen[code] = {"code": code, "name": name, "within": parent}
    out = sorted(seen.values(), key=lambda a: (a["within"], a["name"]))
    if q:
        ql = q.lower()
        out = [a for a in out if ql in a["name"].lower() or ql in a["code"].lower() or ql in a["within"].lower()]
    return out[:limit]


def _parent(level: str) -> str:
    order = ["state", "district", "block", "cluster", "school"]
    i = order.index(level)
    return order[i - 1] if i else "state"


# ---------------------------------------------------------------- members and invites


def _mask(phone: str | None) -> str:
    return f"{phone[3:5]}••••{phone[-4:]}" if phone else ""


def _invite_status(inv: Invite) -> str:
    if inv.revoked_at:
        return "revoked"
    if inv.used_at:
        return "used"
    return "expired" if _aware(inv.expires_at) < now() else "pending"


def member_out(db: Session, u: User, pending: Invite | None = None) -> dict:
    status = ("inactive" if not u.active else "active" if u.pin_hash
              else "invited" if pending is not None else "not_signed_up")
    return {"id": u.id, "name": u.name, "role": u.role, "language": u.language, "scope_level": u.scope_level,
            "area": area_label(db, u.scope_level, u.scope_code), "phone": _mask(u.phone), "status": status}


def invite_out(db: Session, inv: Invite, names: dict[int, str] | None = None) -> dict:
    progs = {p.code: p.name for p in db.scalars(select(Programme))}
    inviter = (names or {}).get(inv.invited_by or 0) or (db.get(User, inv.invited_by).name if inv.invited_by else "Awaaz set-up")
    return {"id": inv.id, "kind": inv.kind, "name": inv.name, "phone": _mask(inv.phone), "role": inv.role,
            "scope_level": inv.scope_level, "area": area_label(db, inv.scope_level, inv.scope_code),
            "programmes": [{"code": c, "name": progs.get(c, c)} for c in inv.programmes],
            "invited_by": inviter, "created_at": _aware(inv.created_at).isoformat() if inv.created_at else None,
            "expires_at": _aware(inv.expires_at).isoformat(), "status": _invite_status(inv)}


def members(db: Session, manager: User, programme: str, q: str = "", limit: int = 25) -> dict:
    """People in the programme the manager looks after: those who sign in first, then invited, then the rest."""
    _require_manager(manager)
    if programme not in _manager_programmes(db, manager):
        raise TeamError("You do not manage that programme", 403)
    people = list(db.scalars(select(User).join(UserProgramme, UserProgramme.user_id == User.id)
                             .where(UserProgramme.programme_code == programme).order_by(User.name)))
    people = [u for u in people if u.id != manager.id and manages_person(db, manager, u)]
    if q:
        ql = q.lower()
        people = [u for u in people if ql in u.name.lower() or (u.phone and q.replace(" ", "") in u.phone)]
    pending = {i.user_id: i for i in db.scalars(select(Invite).where(
        Invite.user_id.is_not(None), Invite.used_at.is_(None), Invite.revoked_at.is_(None))) if _invite_status(i) == "pending"}
    rank = {"active": 0, "invited": 1, "not_signed_up": 2, "inactive": 3}

    def order(u: User) -> tuple[int, str]:
        status = "inactive" if not u.active else "active" if u.pin_hash else "invited" if u.id in pending else "not_signed_up"
        return rank[status], u.name.lower()

    people.sort(key=order)
    return {"total": len(people), "members": [member_out(db, u, pending.get(u.id)) for u in people[:limit]]}


def invites(db: Session, manager: User, programme: str) -> list[dict]:
    _require_manager(manager)
    if programme not in _manager_programmes(db, manager):
        raise TeamError("You do not manage that programme", 403)
    rows = db.scalars(select(Invite).where(Invite.used_at.is_(None), Invite.revoked_at.is_(None))
                      .order_by(Invite.created_at.desc()))
    out = []
    for inv in rows:
        if programme not in inv.programmes:
            continue
        if manager.role != "admin" and inv.invited_by != manager.id:
            p = place(db, inv.scope_level, inv.scope_code)
            if p is None or not p.inside(manager.scope_level, manager.scope_code):
                continue
        out.append(invite_out(db, inv))
    return out


@dataclass
class InviteRequest:
    name: str
    phone: str
    role: str
    scope_level: str
    scope_code: str
    programmes: list[str]
    language: str = "en"


def _check_request(db: Session, manager: User, req: InviteRequest) -> tuple[str, Place]:
    _require_manager(manager)
    name = " ".join(req.name.split())
    if not name or len(name) > 200:
        raise TeamError("Enter the person's name")
    try:
        phone = normalise_phone(req.phone)
    except PinError as e:
        raise TeamError(str(e)) from e
    if req.role not in INVITES[manager.role]:
        raise TeamError("You cannot invite someone with that role", 403)
    if req.scope_level not in ROLE_LEVELS[req.role]:
        raise TeamError(f"A {req.role.replace('_', ' ')} looks after a {' or '.join(ROLE_LEVELS[req.role])}")
    if req.language not in LANGUAGES:
        raise TeamError("Choose English, Hindi, Kannada or Telugu")
    mine = _manager_programmes(db, manager)
    if not req.programmes:
        raise TeamError("Choose at least one programme")
    for code in req.programmes:
        if code not in mine:
            raise TeamError("You can only invite people into your own programmes", 403)
    where = place(db, req.scope_level, req.scope_code if req.scope_level != "all" else "")
    if where is None:
        raise TeamError("That area was not found")
    if manager.role != "admin" and not where.inside(manager.scope_level, manager.scope_code):
        raise TeamError("That area is outside the area you look after", 403)
    if req.scope_level != "all":
        for code in req.programmes:
            if not area_has_programme(db, req.scope_level, where.code, code):
                raise TeamError(f"{where.name} has no {mine[code].name} schools")
    return phone, where


def create_invite(db: Session, manager: User, req: InviteRequest) -> dict:
    """-> {"invite": ..., "token": ...} for a new link, or {"added": member} when the person already signs in."""
    phone, where = _check_request(db, manager, req)
    existing = db.scalars(select(User).where(User.phone == phone)).first()
    if existing is not None:
        same = existing.role == req.role and existing.scope_level == req.scope_level and existing.scope_code == where.code
        if not same:
            raise TeamError(f"This number belongs to {existing.name}, a {existing.role.replace('_', ' ')} for "
                            f"{area_label(db, existing.scope_level, existing.scope_code)}. Invite them with that role and area.", 409)
        if existing.pin_hash and existing.active:
            have = {m.programme_code for m in db.scalars(select(UserProgramme).where(UserProgramme.user_id == existing.id))}
            for code in req.programmes:
                if code not in have:
                    db.add(UserProgramme(user_id=existing.id, programme_code=code))
            audit.record(db, manager.id, "team_add", "user", existing.id, programmes=req.programmes)
            db.commit()
            return {"added": member_out(db, existing)}
    # A newer invite for the same number replaces an older one still waiting.
    for old in db.scalars(select(Invite).where(Invite.phone == phone, Invite.kind == "join",
                                               Invite.used_at.is_(None), Invite.revoked_at.is_(None))):
        old.revoked_at = now()
    token, hashed = new_token()
    inv = Invite(token_hash=hashed, kind="join", name=" ".join(req.name.split()), phone=phone, role=req.role,
                 scope_level=req.scope_level, scope_code=where.code, language=req.language,
                 programmes=list(dict.fromkeys(req.programmes)), invited_by=manager.id,
                 user_id=existing.id if existing else None, expires_at=now() + timedelta(days=get_settings().invite_days))
    db.add(inv)
    db.flush()
    audit.record(db, manager.id, "invite", "invite", inv.id, role=req.role, programmes=inv.programmes)
    db.commit()
    return {"invite": invite_out(db, inv), "token": token}


def _own_invite(db: Session, manager: User, invite_id: int) -> Invite:
    _require_manager(manager)
    inv = db.get(Invite, invite_id)
    if inv is None:
        raise TeamError("Invite not found", 404)
    if manager.role != "admin" and inv.invited_by != manager.id:
        p = place(db, inv.scope_level, inv.scope_code)
        mine = _manager_programmes(db, manager)
        if p is None or not p.inside(manager.scope_level, manager.scope_code) or not set(inv.programmes) & set(mine):
            raise TeamError("Invite not found", 404)
    return inv


def renew_invite(db: Session, manager: User, invite_id: int) -> dict:
    """A fresh link (the old one stops working) that lasts another INVITE_DAYS."""
    inv = _own_invite(db, manager, invite_id)
    if inv.used_at or inv.revoked_at:
        raise TeamError("This invite was already used or cancelled", 409)
    token, inv.token_hash = new_token()
    inv.expires_at = now() + timedelta(days=get_settings().invite_days)
    audit.record(db, manager.id, "invite_renew", "invite", inv.id)
    db.commit()
    return {"invite": invite_out(db, inv), "token": token}


def revoke_invite(db: Session, manager: User, invite_id: int) -> None:
    inv = _own_invite(db, manager, invite_id)
    if not inv.used_at:
        inv.revoked_at = now()
        audit.record(db, manager.id, "invite_revoke", "invite", inv.id)
        db.commit()


def _managed(db: Session, manager: User, user_id: int) -> User:
    _require_manager(manager)
    person = db.get(User, user_id)
    if person is None or person.id == manager.id or not manages_person(db, manager, person):
        raise TeamError("Person not found", 404)
    return person


def reset_link(db: Session, manager: User, user_id: int) -> dict:
    """A link for someone who forgot their PIN. Setting the new PIN signs them out everywhere else."""
    person = _managed(db, manager, user_id)
    if not person.pin_hash or not person.phone:
        raise TeamError(f"{person.name} has not set a PIN yet: send them an invite instead", 409)
    for old in db.scalars(select(Invite).where(Invite.user_id == person.id, Invite.kind == "reset",
                                               Invite.used_at.is_(None), Invite.revoked_at.is_(None))):
        old.revoked_at = now()
    token, hashed = new_token()
    progs = [m.programme_code for m in db.scalars(select(UserProgramme).where(UserProgramme.user_id == person.id))]
    inv = Invite(token_hash=hashed, kind="reset", name=person.name, phone=person.phone, role=person.role,
                 scope_level=person.scope_level, scope_code=person.scope_code, language=person.language,
                 programmes=progs, invited_by=manager.id, user_id=person.id,
                 expires_at=now() + timedelta(days=get_settings().invite_days))
    db.add(inv)
    db.flush()
    audit.record(db, manager.id, "pin_reset_link", "user", person.id)
    db.commit()
    return {"invite": invite_out(db, inv), "token": token}


def remove_from_programme(db: Session, manager: User, user_id: int, programme: str) -> dict:
    """Take someone out of a programme. Out of their last one, they can no longer sign in."""
    person = _managed(db, manager, user_id)
    if programme not in _manager_programmes(db, manager):
        raise TeamError("You do not manage that programme", 403)
    link = db.get(UserProgramme, (person.id, programme))
    if link is not None:
        db.delete(link)
        db.flush()
    left = db.scalar(select(UserProgramme.programme_code).where(UserProgramme.user_id == person.id).limit(1))
    if left is None and person.role not in ("admin", "leadership"):
        person.active = False
        person.session_version = (person.session_version or 0) + 1
    audit.record(db, manager.id, "team_remove", "user", person.id, programme=programme)
    db.commit()
    return member_out(db, person)


# ---------------------------------------------------------------- the person's side


def find_invite(db: Session, token: str) -> Invite:
    inv = db.scalars(select(Invite).where(Invite.token_hash == token_hash(token or ""))).first()
    if inv is None or inv.revoked_at:
        raise TeamError("This link does not work any more. Ask the person who sent it for a new one.", 404)
    if inv.used_at:
        raise TeamError("This link has been used. Sign in with your phone number and PIN.", 410)
    if _aware(inv.expires_at) < now():
        raise TeamError("This link has expired. Ask the person who sent it for a new one.", 410)
    return inv


def invite_view(db: Session, token: str) -> dict:
    inv = find_invite(db, token)
    out = invite_out(db, inv)
    out.pop("id")
    existing = db.get(User, inv.user_id) if inv.user_id else None
    out["has_pin"] = bool(existing and existing.pin_hash)
    return out


def accept(db: Session, token: str, pin: str) -> User:
    inv = find_invite(db, token)
    try:
        check_pin(pin)
    except PinError as e:
        raise TeamError(str(e)) from e
    user = db.get(User, inv.user_id) if inv.user_id else db.scalars(select(User).where(User.phone == inv.phone)).first()
    if user is None:
        user = User(imis_user_id=f"awaaz:{inv.phone}", name=inv.name, role=inv.role, language=inv.language,
                    scope_level=inv.scope_level, scope_code=inv.scope_code, phone=inv.phone)
        db.add(user)
        db.flush()
    elif inv.kind == "join":
        clash = db.scalars(select(User).where(User.phone == inv.phone, User.id != user.id)).first()
        if clash is not None:
            raise TeamError("This phone number is already used by someone else. Ask for a new invite.", 409)
        user.phone, user.name, user.language = inv.phone, inv.name, inv.language
        user.role, user.scope_level, user.scope_code = inv.role, inv.scope_level, inv.scope_code
    if inv.kind == "join":
        have = {m.programme_code for m in db.scalars(select(UserProgramme).where(UserProgramme.user_id == user.id))}
        for code in inv.programmes:
            if code not in have and db.get(Programme, code) is not None:
                db.add(UserProgramme(user_id=user.id, programme_code=code))
    user.pin_hash, user.active, user.failed_pins, user.locked_until = hash_pin(pin), True, 0, None
    user.session_version = (user.session_version or 0) + 1  # any session from before the new PIN ends
    inv.used_at = now()
    audit.record(db, user.id, "invite_accept" if inv.kind == "join" else "pin_reset", "invite", inv.id)
    db.commit()
    return user


# A real hash to compare against when the number is unknown, so a wrong number takes as long as a wrong PIN.
_DUMMY = hash_pin("480213")


def sign_in(db: Session, phone_raw: str, pin: str) -> User:
    wrong = TeamError("That phone number and PIN do not match. Check both, or ask your programme lead for a new link.", 401)
    try:
        phone = normalise_phone(phone_raw)
    except PinError as e:
        raise TeamError(str(e)) from e
    user = db.scalars(select(User).where(User.phone == phone)).first()
    if user is None or not user.pin_hash or not user.active:
        verify_pin(pin, _DUMMY)
        raise wrong
    locked = _aware(user.locked_until)
    if locked and locked > now():
        minutes = max(1, int((locked - now()).total_seconds() // 60) + 1)
        raise TeamError(f"Too many wrong PINs. Try again in {minutes} minutes, or ask your programme lead for a new link.", 429)
    if not verify_pin(pin, user.pin_hash):
        user.failed_pins = (user.failed_pins or 0) + 1
        if user.failed_pins >= MAX_TRIES:
            user.failed_pins, user.locked_until = 0, now() + timedelta(minutes=LOCK_MINUTES)
            audit.record(db, user.id, "pin_locked", "user", user.id)
        db.commit()
        raise wrong
    user.failed_pins, user.locked_until = 0, None
    audit.record(db, user.id, "login", "user", user.id, method="pin")
    db.commit()
    return user
