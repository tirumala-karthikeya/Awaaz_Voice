"""One command to get a working database.

    python -m app.scripts.bootstrap            # create tables, load setup, import IMIS mock
    python -m app.scripts.bootstrap --reset    # drop everything first

Sample reports (made-up submissions for demos) load only when SAMPLE_REPORTS=true: into an
empty database, and later only for templates with none yet. With it off, any sample reports
already loaded are removed, with their reviews, recordings and the summaries written from them.
Reports people sent are never touched.

Every sample report is checked against its template with the same flow engine
the app uses, so a broken template or generator shows up here.
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.business_logic import flow_engine
from app.core.config import get_settings
from app.core.db import Base, SessionLocal, engine
from app.core.migrate import add_missing_columns
from app.models import (
    Recording,
    School,
    Submission,
    SubmissionReview,
    Summary,
    Template,
    User,
)
from app.scripts import generate_sample_data, import_imis, load_config

DATA = Path("data")


def load_sample(db: Session, path: Path, only: set[str] | None = None) -> dict:
    templates = {t.code: {"code": t.code, "name": t.name, "fields": t.fields, "flow": t.flow} for t in db.scalars(select(Template))}
    views = {t.code: t.view for t in db.scalars(select(Template))}
    schools = dict(db.execute(select(School.imis_code, School.id)).all())
    users = dict(db.execute(select(User.imis_user_id, User.id)).all())
    ok, bad = 0, []
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if only is not None and r["template_code"] not in only:
                continue
            when = date.fromisoformat(r["report_date"])
            state = flow_engine.evaluate(templates[r["template_code"]], r["data"], r["language"], today=when)
            if not state.complete:
                bad.append({"template": r["template_code"], "errors": state.errors, "missing": state.missing})
                continue
            db.add(Submission(template_code=r["template_code"], programme_code=r["programme_code"],
                              view=views[r["template_code"]], school_id=schools[r["school_imis_code"]],
                              user_id=users[r["user_imis_id"]], channel=r["channel"], language=r["language"],
                              status=r["status"], report_date=when, data=state.data, is_sample=True))
            ok += 1
    db.commit()
    return {"loaded": ok, "rejected": len(bad), "first_rejections": bad[:3]}


def clear_sample(db: Session) -> dict:
    """Remove sample reports and everything hanging off them; real reports stay."""
    ids = select(Submission.id).where(Submission.is_sample.is_(True))
    out = {
        "reviews": db.execute(delete(SubmissionReview).where(SubmissionReview.submission_id.in_(ids))).rowcount,
        "recordings": db.execute(delete(Recording).where(Recording.submission_id.in_(ids))).rowcount,
        "reports": db.execute(delete(Submission).where(Submission.is_sample.is_(True))).rowcount,
        "summaries": db.execute(delete(Summary).where(Summary.sample_data.is_(True))).rowcount,
    }
    db.commit()
    return out


def run(reset: bool = False, end: date | None = None, sample: bool | None = None) -> dict:
    sample = get_settings().sample_reports if sample is None else sample
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    out: dict = {}
    if added := add_missing_columns(engine):
        out["columns_added"] = added
    with SessionLocal() as db:
        out["config"] = load_config.load(db)
        if not (DATA / "imis_mock" / "schools.csv").exists() or reset:
            out["generated"] = generate_sample_data.generate(DATA, end or date.today())
        out["imis"] = import_imis.import_dir(db, DATA / "imis_mock")
        out["demo_logins"] = import_imis.mark_demo_logins(db)
        if not sample:
            if db.scalar(select(func.count(Submission.id)).where(Submission.is_sample.is_(True))):
                out["sample_removed"] = clear_sample(db)
        elif db.scalar(select(func.count(Submission.id))) == 0:
            out["sample"] = load_sample(db, DATA / "sample" / "submissions.jsonl")
        else:
            # A template added since this database was filled gets its sample reports too;
            # everything already there (including reports people entered) is left alone.
            used = set(db.scalars(select(Submission.template_code).distinct()))
            new = {t for t in db.scalars(select(Template.code))} - used
            if new:
                out["sample_added"] = {"templates": sorted(new), **load_sample(db, DATA / "sample" / "submissions.jsonl", new)}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--end", help="last day of sample data (default today)")
    a = ap.parse_args()
    print(json.dumps(run(a.reset, date.fromisoformat(a.end) if a.end else None), indent=2))
