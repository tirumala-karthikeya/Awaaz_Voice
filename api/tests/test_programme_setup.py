"""Taking a programme out of the setup file removes it, or archives it when old reports point at it."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.business_logic.scoping import user_programmes
from app.core.db import Base, make_engine
from app.models import Programme, ProgrammeSchool, School, Summary, User, UserProgramme
from app.scripts import bootstrap, import_imis, load_config
from tests.conftest import _TMP


def test_a_programme_taken_out_of_the_setup_goes(seeded):
    engine = make_engine(f"sqlite:///{_TMP / 'setup.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as db:
        load_config.load(db)
        import_imis.import_dir(db, bootstrap.DATA / "imis_mock")
        school = db.scalars(select(School)).first()
        lead = db.scalars(select(User).where(User.imis_user_id == "DEMO-LEAD")).one()
        db.add_all([Programme(code="unused", name="Unused"), Programme(code="reported", name="Reported")])
        db.flush()
        db.add_all([ProgrammeSchool(programme_code="unused", school_id=school.id),
                    UserProgramme(user_id=lead.id, programme_code="reported"),
                    Summary(user_id=lead.id, programme_code="reported", period_from=date(2026, 12, 1),
                            period_to=date(2026, 12, 8), title="Old write-up")])
        db.commit()

        out = load_config.load(db)
        assert sorted(out["removed"]) == ["reported", "unused"]
        assert db.get(Programme, "unused") is None
        assert db.get(Programme, "reported").status == "archived", "kept for the summary that points at it"
        assert not db.scalars(select(UserProgramme).where(UserProgramme.programme_code == "reported")).all()
        assert [p.code for p in user_programmes(db, lead)] == ["step", "pbl", "shikshagraha"]
        assert "removed" not in load_config.load(db), "nothing left to remove the second time"
    engine.dispose()
