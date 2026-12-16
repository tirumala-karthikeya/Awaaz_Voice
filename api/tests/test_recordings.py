"""Voice notes kept for the reviewer: kept on reading, attached on sending, heard by those who see the report."""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.business_logic import recordings
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AuditLog, Recording
from tests.conftest import login
from tests.test_phase2 import SILENCE_2S, _crp_school, _fresh_limits, fake_ai  # noqa: F401 (fixtures)

API = "/api/v1"
MP3 = b"ID3" + b"\xff\xfb" * 4000  # stands in for ffmpeg's output: 8 KB, about 2 s at 32 kbit/s
REPORT = {"classrooms_observed": 3, "observation_score": 3, "hm_discussion_done": True,
          "action_points": "Group work in maths"}


pytestmark = pytest.mark.usefixtures("fake_ai")  # audio converts, speech is heard, the LLM is a stand-in


@pytest.fixture
def mp3(monkeypatch):
    monkeypatch.setattr("app.services.audio.to_mp3_mono", lambda audio: MP3)


def _read_note(client, h):
    r = client.post(f"{API}/voice-notes/read", data={"template_code": "step_crp_visit", "language": "en"},
                    files={"audio": ("note.webm", b"fake-webm", "audio/webm;codecs=opus")}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _send(client, h, recording_id, channel="voice"):
    from datetime import date
    body = {"template_code": "step_crp_visit", "programme_code": "step", "school_id": _crp_school(client, h),
            "data": {**REPORT, "visit_date": date.today().isoformat()}, "channel": channel, "language": "en",
            "transcript": "I observed three classrooms today", "recording_id": recording_id}
    r = client.post(f"{API}/submissions", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_the_reviewer_can_listen_to_the_voice_note(client, mp3):
    crp = login(client, "DEMO-CRP-G1")
    note = _read_note(client, crp)
    assert isinstance(note["recording_id"], int)
    sub_id = _send(client, crp, note["recording_id"])

    lead = login(client, "DEMO-PL-KA")  # reviews reports from Karnataka
    report = client.get(f"{API}/submissions/{sub_id}", headers=lead).json()
    until = (datetime.now(UTC) + timedelta(days=get_settings().recording_days)).date().isoformat()
    assert report["recording"] == {"seconds": 2, "kept_until": until}
    audio = client.get(f"{API}/submissions/{sub_id}/recording", headers=lead)
    assert audio.status_code == 200
    assert audio.headers["content-type"] == "audio/mpeg" and audio.content == MP3
    assert "no-store" in audio.headers["cache-control"]
    with SessionLocal() as db:
        listens = db.scalars(select(AuditLog).where(AuditLog.action == "submission.listen",
                                                    AuditLog.entity_id == str(sub_id))).all()
        assert len(listens) == 1


def test_people_outside_the_area_cannot_listen(client, mp3):
    crp = login(client, "DEMO-CRP-G1")
    sub_id = _send(client, crp, _read_note(client, crp)["recording_id"])
    bihar = login(client, "DEMO-PL-BR")
    assert client.get(f"{API}/submissions/{sub_id}/recording", headers=bihar).status_code == 404


def test_a_voice_note_attaches_only_to_its_own_persons_voice_report(client, mp3):
    crp = login(client, "DEMO-CRP-G1")
    rec = _read_note(client, crp)["recording_id"]
    other = login(client, "DEMO-CRP-G2")
    other_note = _read_note(client, other)["recording_id"]
    sub_id = _send(client, crp, other_note)  # someone else's note: the report saves, without audio
    assert client.get(f"{API}/submissions/{sub_id}", headers=crp).json()["recording"] is None
    form_id = _send(client, crp, rec, channel="form")  # a typed form has no voice note
    assert client.get(f"{API}/submissions/{form_id}/recording", headers=crp).status_code == 404
    first = _send(client, crp, rec)
    second = _send(client, crp, rec)  # one note, one report
    assert client.get(f"{API}/submissions/{first}", headers=crp).json()["recording"] is not None
    assert client.get(f"{API}/submissions/{second}", headers=crp).json()["recording"] is None


def test_nothing_is_kept_when_keeping_is_off(client, mp3, monkeypatch):
    monkeypatch.setattr(get_settings(), "recording_days", 0)
    crp = login(client, "DEMO-CRP-G1")
    assert _read_note(client, crp)["recording_id"] is None


def test_old_recordings_are_deleted(client, mp3):
    crp = login(client, "DEMO-CRP-G1")
    sent = _read_note(client, crp)["recording_id"]
    sub_id = _send(client, crp, sent)
    unsent = _read_note(client, crp)["recording_id"]
    days = get_settings().recording_days
    with SessionLocal() as db:
        db.get(Recording, unsent).created_at = datetime.now(UTC) - timedelta(days=1, minutes=1)
        db.get(Recording, sent).created_at = datetime.now(UTC) - timedelta(days=days - 1)
        db.commit()
        assert recordings.purge(db) == 1  # the unsent one, a day old; the sent one has a day left
        db.commit()
        db.get(Recording, sent).created_at = datetime.now(UTC) - timedelta(days=days, minutes=1)
        db.commit()
    # Past its time it is no longer offered, even before the next clean-up runs.
    assert client.get(f"{API}/submissions/{sub_id}/recording", headers=crp).status_code == 404
    with SessionLocal() as db:
        assert recordings.purge(db) == 1
        db.commit()
        assert db.get(Recording, sent) is None


def test_the_browsers_file_is_kept_when_it_cannot_be_converted(client, monkeypatch):
    def broken(audio):
        raise RuntimeError("no ffmpeg")
    monkeypatch.setattr("app.services.audio.to_mp3_mono", broken)
    crp = login(client, "DEMO-CRP-G1")
    sub_id = _send(client, crp, _read_note(client, crp)["recording_id"])
    audio = client.get(f"{API}/submissions/{sub_id}/recording", headers=crp)
    assert audio.headers["content-type"] == "audio/webm" and audio.content == b"fake-webm"


def test_the_player_can_ask_for_parts_of_the_file(client, mp3):
    crp = login(client, "DEMO-CRP-G1")
    sub_id = _send(client, crp, _read_note(client, crp)["recording_id"])
    url = f"{API}/submissions/{sub_id}/recording"
    whole = client.get(url, headers=crp)
    assert whole.headers["accept-ranges"] == "bytes" and whole.headers["content-length"] == str(len(MP3))
    first = client.get(url, headers={**crp, "Range": "bytes=0-"})
    assert first.status_code == 206 and first.content == MP3
    assert first.headers["content-range"] == f"bytes 0-{len(MP3) - 1}/{len(MP3)}"
    middle = client.get(url, headers={**crp, "Range": "bytes=100-199"})
    assert middle.status_code == 206 and middle.content == MP3[100:200]
    tail = client.get(url, headers={**crp, "Range": "bytes=-10"})
    assert tail.content == MP3[-10:]
    assert client.get(url, headers={**crp, "Range": f"bytes={len(MP3)}-"}).status_code == 416
    with SessionLocal() as db:  # the whole file and the first range are listens; seeking is not
        listens = db.scalars(select(AuditLog).where(AuditLog.action == "submission.listen",
                                                    AuditLog.entity_id == str(sub_id))).all()
        assert len(listens) == 2


@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="needs ffmpeg")
def test_the_kept_mp3_says_how_long_it_is():
    import subprocess

    from app.services.audio import to_mp3_mono
    wav = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                          "-f", "wav", "pipe:1"], capture_output=True, check=True).stdout
    mp3 = to_mp3_mono(wav)
    assert b"Xing" in mp3[:4096] or b"Info" in mp3[:4096]  # the length header players read
    assert 3 * 3500 < len(mp3) < 3 * 4500 + 2000         # about 32 kbit/s
