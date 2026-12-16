"""Phone numbers, PINs, the column migration and ending sessions."""
import pytest
from sqlalchemy import create_engine, inspect, text

from app.core.migrate import add_missing_columns
from app.core.pins import PinError, check_pin, hash_pin, normalise_phone, verify_pin
from tests.conftest import _TMP


@pytest.mark.parametrize("raw", ["9845012345", "98450 12345", "+91 98450-12345", "919845012345", "09845012345"])
def test_phone_numbers_are_written_one_way(raw):
    assert normalise_phone(raw) == "+919845012345"


@pytest.mark.parametrize("raw", ["", "12345", "5845012345", "+1 415 555 0100", "98450123456"])
def test_bad_phone_numbers_are_refused(raw):
    with pytest.raises(PinError):
        normalise_phone(raw)


@pytest.mark.parametrize("pin", ["", "1234", "12345a", "1234567", "111111", "123456", "654321", "345678", "121121"])
def test_weak_or_malformed_pins_are_refused(pin):
    with pytest.raises(PinError):
        check_pin(pin)


def test_a_pin_is_stored_as_a_salted_hash():
    check_pin("482917")
    a, b = hash_pin("482917"), hash_pin("482917")
    assert a != b and "482917" not in a, "salted: the same PIN hashes differently"
    assert verify_pin("482917", a) and not verify_pin("482918", a)
    assert not verify_pin("482917", "") and not verify_pin("482917", "plain$text")


def test_an_older_database_gets_the_new_columns():
    import app.models  # noqa: F401  (registers the tables)

    engine = create_engine(f"sqlite:///{_TMP / 'old.db'}")
    with engine.begin() as c:  # the users table as it was before sign-in existed
        c.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, imis_user_id VARCHAR(64), name VARCHAR(200), "
                       "role VARCHAR(32), language VARCHAR(8), scope_level VARCHAR(16), scope_code VARCHAR(64), "
                       "phone_masked VARCHAR(20), is_demo_login BOOLEAN, demo_label VARCHAR(120))"))
        c.execute(text("INSERT INTO users (id, imis_user_id, name, role) VALUES (1, 'X', 'Old person', 'crp')"))
    added = add_missing_columns(engine)
    assert {"users.phone", "users.pin_hash", "users.active", "users.session_version"} <= set(added)
    with engine.connect() as c:
        row = c.execute(text("SELECT phone, pin_hash, active, session_version FROM users")).one()
    assert row == (None, "", 1, 0), "old rows get the defaults"
    assert "ix_users_phone" in {i["name"] for i in inspect(engine).get_indexes("users")}
    assert add_missing_columns(engine) == [], "nothing to do the second time"


def test_a_new_session_version_ends_old_sessions(client):
    from app.core.db import SessionLocal
    from app.models import User
    from tests.conftest import login

    h = login(client, "DEMO-CRP-G1")
    assert client.get("/api/v1/auth/me", headers=h).status_code == 200
    with SessionLocal() as db:
        u = db.query(User).filter_by(imis_user_id="DEMO-CRP-G1").one()
        u.session_version += 1
        db.commit()
    r = client.get("/api/v1/auth/me", headers=h)
    assert r.status_code == 401 and "sign in again" in r.json()["detail"]
    assert client.get("/api/v1/auth/me", headers=login(client, "DEMO-CRP-G1")).status_code == 200
