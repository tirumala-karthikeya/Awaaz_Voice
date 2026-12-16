"""Import schools and users from an IMIS export (CSV), using seed/imis_mapping.yaml.

    python -m app.scripts.import_imis --dir data/imis_mock

Upserts by IMIS code, so it can run again after each IMIS export.
Phone numbers are stored masked (last 4 digits only).
When IMIS offers an API, replace the CSV reader with an API client; the
mapping and upsert stay the same.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import yaml
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import GeoUnit, Programme, ProgrammeSchool, School, User, UserProgramme
from app.scripts.load_config import SEED_DIR


def _read(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _mask(phone: str) -> str:
    digits = "".join(c for c in phone if c.isdigit())
    return f"******{digits[-4:]}" if len(digits) >= 4 else ""


def import_dir(db: Session, folder: Path, mapping_path: Path = SEED_DIR / "imis_mapping.yaml") -> dict:
    m = yaml.safe_load(mapping_path.read_text(encoding="utf-8"))
    sm, um = m["schools"], m["users"]
    programmes = {p.code for p in db.scalars(select(Programme))}
    unknown_programmes: set[str] = set()

    # --- schools + geography
    existing = {s.imis_code: s for s in db.scalars(select(School))}
    geo = {g.code: g for g in db.scalars(select(GeoUnit))}
    memberships: list[tuple[str, str]] = []
    rows = _read(folder / "schools.csv")
    for r in rows:
        chain = [("state", r[sm["state_code"]], r[sm["state_name"]], None),
                 ("district", r[sm["district_code"]], r[sm["district_name"]], r[sm["state_code"]]),
                 ("block", r[sm["block_code"]], r[sm["block_name"]], r[sm["district_code"]]),
                 ("cluster", r[sm["cluster_code"]], r[sm["cluster_name"]], r[sm["block_code"]])]
        for level, code, name, parent in chain:
            if code not in geo:
                geo[code] = GeoUnit(code=code, name=name, level=level, parent_code=parent)
                db.add(geo[code])
        code = r[sm["imis_code"]]
        s = existing.get(code) or School(imis_code=code)
        s.name = r[sm["name"]]
        s.state_code, s.district_code = r[sm["state_code"]], r[sm["district_code"]]
        s.block_code, s.cluster_code = r[sm["block_code"]], r[sm["cluster_code"]]
        s.management = r.get(sm["management"], "government") or "government"
        s.lowest_grade = int(r.get(sm["lowest_grade"]) or 1)
        s.highest_grade = int(r.get(sm["highest_grade"]) or 8)
        s.enrolment = int(r.get(sm["enrolment"]) or 0)
        db.add(s)
        existing[code] = s
        for p in filter(None, (r.get(sm["programmes"]) or "").split(";")):
            (memberships.append((code, p)) if p in programmes else unknown_programmes.add(p))
    db.flush()

    db.execute(delete(ProgrammeSchool))
    for code, p in set(memberships):
        db.add(ProgrammeSchool(programme_code=p, school_id=existing[code].id))

    # --- users
    roles, langs = m["roles"], m["languages"]
    users = {u.imis_user_id: u for u in db.scalars(select(User))}
    user_progs: list[tuple[str, str]] = []
    skipped = 0
    for r in _read(folder / "users.csv"):
        role = roles.get(r[um["role"]])
        if role is None:
            skipped += 1
            continue
        uid = r[um["imis_user_id"]]
        u = users.get(uid) or User(imis_user_id=uid)
        u.name, u.role = r[um["name"]], role
        u.language = langs.get(r.get(um["language"], ""), "en")
        u.scope_level = r[um["scope_level"]] or "school"
        u.scope_code = r[um["scope_code"]] or ""
        u.phone_masked = _mask(r.get(um["phone"], ""))
        db.add(u)
        users[uid] = u
        for p in filter(None, (r.get(um["programmes"]) or "").split(";")):
            (user_progs.append((uid, p)) if p in programmes else unknown_programmes.add(p))
    db.flush()
    db.execute(delete(UserProgramme))
    for uid, p in set(user_progs):
        db.add(UserProgramme(user_id=users[uid].id, programme_code=p))
    db.commit()
    return {"schools": len(rows), "users": len(users), "programme_memberships": len(set(memberships)),
            "skipped_users_unknown_role": skipped, "unknown_programmes": sorted(unknown_programmes)}


def mark_demo_logins(db: Session, path: Path = SEED_DIR / "demo_logins.yaml") -> int:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    n = 0
    for item in cfg["demo_logins"]:
        u = db.scalars(select(User).where(User.imis_user_id == item["imis_user_id"])).first()
        if u:
            u.is_demo_login, u.demo_label = True, item["label"]
            n += 1
    db.commit()
    return n


if __name__ == "__main__":
    from app.core.db import SessionLocal

    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data/imis_mock")
    args = ap.parse_args()
    with SessionLocal() as db:
        print(import_dir(db, Path(args.dir)))
        print({"demo_logins": mark_demo_logins(db)})
