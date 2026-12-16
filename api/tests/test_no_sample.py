"""With SAMPLE_REPORTS off: sample reports go, real ones stay, and every dashboard still works empty.

Runs on its own database so the sample-filled one the other tests share is left alone.
"""
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.core.db import Base, get_db, make_engine
from app.models import (
    Programme,
    School,
    Submission,
    SubmissionReview,
    Summary,
    Template,
    User,
)
from app.scripts import bootstrap, import_imis, load_config
from tests.conftest import _TMP, END

API = "/api/v1"
PERIOD = {"from": "2026-09-10", "to": "2026-12-08"}


@pytest.fixture(scope="module")
def empty_db(seeded):
    """A second database with the same setup and people, sample reports loaded then cleared, one real report."""
    engine = make_engine(f"sqlite:///{_TMP / 'no-sample.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as db:
        load_config.load(db)
        import_imis.import_dir(db, bootstrap.DATA / "imis_mock")
        import_imis.mark_demo_logins(db)
        bootstrap.load_sample(db, bootstrap.DATA / "sample" / "submissions.jsonl")
        first = db.scalars(select(Submission)).first()
        lead = db.scalars(select(User).where(User.imis_user_id == "DEMO-LEAD")).one()
        db.add(SubmissionReview(submission_id=first.id, reviewer_id=lead.id, decision="approve"))
        db.add(Summary(user_id=lead.id, programme_code=first.programme_code, period_from=END, period_to=END,
                       title="Sample summary", sample_data=True))
        real = Submission(template_code=first.template_code, programme_code=first.programme_code, view=first.view,
                          school_id=db.scalars(select(School.id)).first(), user_id=lead.id, report_date=END,
                          data=first.data, is_sample=False)
        db.add(real)
        db.commit()
        removed = bootstrap.clear_sample(db)
    yield Session, removed, real.id
    engine.dispose()


def test_clearing_removes_sample_reports_only(empty_db):
    Session, removed, real_id = empty_db
    assert removed["reports"] > 100 and removed["reviews"] == 1 and removed["summaries"] == 1
    with Session() as db:
        assert db.scalar(select(func.count(Submission.id))) == 1
        assert db.get(Submission, real_id) is not None
        assert db.scalar(select(func.count(Summary.id))) == 0
        # the set-up and the people stay: they are needed to sign in and to send real reports
        assert db.scalar(select(func.count(Template.code))) and db.scalar(select(func.count(User.id)))


def test_every_dashboard_loads_with_no_sample_reports(client, empty_db):
    from app.main import app

    Session, _, real_id = empty_db

    def override():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override
    try:
        with Session() as db:
            db.execute(Submission.__table__.delete().where(Submission.id == real_id))
            db.commit()
            tabs = [(p.code, v["code"]) for p in db.scalars(select(Programme)) for v in p.views]
        headers = login_on(client, Session, "DEMO-LEAD")
        for programme, view in tabs:
            r = client.get(f"{API}/dashboard/{programme}/{view}", params=PERIOD, headers=headers)
            assert r.status_code == 200, (programme, view, r.text[:300])
            d = r.json()
            assert d["sample_data"] is False and d["latest"] == [], (programme, view)
            assert d["has_reports"] is False and d["school_count"] > 0, (programme, view)
    finally:
        app.dependency_overrides.pop(get_db, None)


def login_on(client, Session, imis_id: str) -> dict:
    """conftest.login, but for this module's database."""
    with Session() as db:
        uid = db.scalars(select(User.id).where(User.imis_user_id == imis_id)).one()
    token = client.post(f"{API}/auth/demo-login", json={"user_id": uid}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_bootstrap_reads_the_setting(monkeypatch):
    from app.core.config import Settings

    monkeypatch.delenv("SAMPLE_REPORTS", raising=False)
    assert Settings(_env_file=None).sample_reports is False, "a real install starts with no made-up reports"
