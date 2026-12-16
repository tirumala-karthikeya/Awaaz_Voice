import os
import tempfile
from datetime import date
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="awaaz-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP / 'test.db'}"
os.environ["AUTH_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["DEMO_LOGIN"] = "true"
os.environ["SAMPLE_REPORTS"] = "true"  # most tests read the sample reports
for key in ("OPENROUTER_API_KEY", "DEEPGRAM_API_KEY", "ELEVENLABS_API_KEY", "SARVAM_API_KEY"):
    os.environ[key] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

END = date(2026, 12, 8)


@pytest.fixture(scope="session")
def seeded():
    from app.scripts import bootstrap

    bootstrap.DATA = _TMP / "data"
    return bootstrap.run(reset=True, end=END)


@pytest.fixture(scope="session")
def client(seeded):
    from app.main import app

    return TestClient(app)


def login(client, imis_id: str) -> dict:
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        uid = db.scalars(select(User.id).where(User.imis_user_id == imis_id)).one()
    token = client.post("/api/v1/auth/demo-login", json={"user_id": uid}).json()["token"]
    return {"Authorization": f"Bearer {token}"}
