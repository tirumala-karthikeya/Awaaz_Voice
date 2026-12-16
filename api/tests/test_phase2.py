"""Phase 2: voice notes, photos, the spoken call, reading aloud, and review.

AI providers are replaced with stand-ins; the routes, limits, scoping and
flow engine are the real ones.
"""
import io
import json

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.ratelimit import ai_turns, tts_calls
from app.models import School, Submission, User
from tests.conftest import login

API = "/api/v1"
SILENCE_2S = b"RIFF" + b"\0" * 40 + b"\0" * (16000 * 2 * 2)  # header + 2 s of 16 kHz 16-bit mono


@pytest.fixture(autouse=True)
def _fresh_limits():
    ai_turns.reset()
    tts_calls.reset()


@pytest.fixture
def fake_ai(monkeypatch):
    """Audio converts, speech is heard, and the LLM returns `reply`."""
    reply: dict = {}

    class FakeOpenRouter:
        def __init__(self, *a, **k):
            from app.core.config import get_settings
            self.s = get_settings()

        def chat_json(self, messages, schema, model=None):
            reply["_messages"] = messages
            reply["_model"] = model
            return {k: v for k, v in reply.items() if not k.startswith("_")}

    monkeypatch.setattr("app.services.audio.to_wav_16k_mono", lambda audio: SILENCE_2S)
    monkeypatch.setattr("app.services.speech.transcribe", lambda wav, lang: "I observed three classrooms today")
    monkeypatch.setattr("app.business_logic.extraction.OpenRouterClient", FakeOpenRouter)
    return reply


def _crp_school(client, h):
    return client.get(f"{API}/schools", params={"programme": "step"}, headers=h).json()[0]["id"]


def test_features_are_public_and_honest(client):
    r = client.get(f"{API}/system/features")
    assert r.status_code == 200
    f = r.json()
    assert f["form"] is True
    assert f["photo"] is False and f["voice"] == {"en": False, "hi": False, "kn": False, "te": False}


def test_voice_note_without_keys_says_what_is_missing(client, monkeypatch):
    monkeypatch.setattr("app.services.audio.to_wav_16k_mono", lambda audio: SILENCE_2S)
    h = login(client, "DEMO-CRP-G1")
    r = client.post(f"{API}/voice-notes/read", data={"template_code": "step_crp_visit", "language": "en"},
                    files={"audio": ("note.webm", b"fake-webm", "audio/webm")}, headers=h)
    assert r.status_code == 503
    assert "not set up" in r.json()["detail"]


def test_voice_note_fills_fields_and_asks_for_the_rest(client, fake_ai):
    fake_ai.update({"classrooms_observed": 3})
    h = login(client, "DEMO-CRP-G1")
    r = client.post(f"{API}/voice-notes/read", data={"template_code": "step_crp_visit", "language": "en"},
                    files={"audio": ("note.webm", b"fake-webm", "audio/webm")}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transcript"] == "I observed three classrooms today"
    assert body["data"]["classrooms_observed"] == 3
    assert body["data"]["visit_date"]  # default: today
    assert "observation_score" in body["missing"]
    assert body["complete"] is False


def test_too_short_recording_is_refused(client, monkeypatch):
    monkeypatch.setattr("app.services.audio.to_wav_16k_mono", lambda audio: SILENCE_2S[:2000])
    h = login(client, "DEMO-CRP-G1")
    r = client.post(f"{API}/voice-notes/read", data={"template_code": "step_crp_visit"},
                    files={"audio": ("note.webm", b"x", "audio/webm")}, headers=h)
    assert r.status_code == 422
    assert "too short" in r.json()["detail"]


def test_photo_is_read_with_the_vision_model_and_names_rule(client, fake_ai):
    fake_ai.update({"classrooms_observed": 2, "observation_score": 3})
    h = login(client, "DEMO-CRP-G1")
    r = client.post(f"{API}/photos/read", data={"template_code": "step_crp_visit", "language": "kn"},
                    files={"photo": ("sheet.jpg", b"\xff\xd8jpeg", "image/jpeg")}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["observation_score"] == 3
    system = fake_ai["_messages"][0]["content"]
    assert "Never copy a name" in system
    assert fake_ai["_messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_photo_rejects_other_file_types(client, fake_ai):
    h = login(client, "DEMO-CRP-G1")
    r = client.post(f"{API}/photos/read", data={"template_code": "step_crp_visit"},
                    files={"photo": ("sheet.gif", b"GIF89a", "image/gif")}, headers=h)
    assert r.status_code == 415


def test_spoken_call_turn_returns_the_next_question(client, fake_ai):
    fake_ai.update({"classrooms_observed": 3})
    h = login(client, "DEMO-CRP-G1")
    r = client.post(f"{API}/flow/step_crp_visit/voice-turn",
                    data={"language": "kn", "data": json.dumps({"hm_discussion_done": True})},
                    files={"audio": ("turn.webm", b"x", "audio/webm")}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data"]["hm_discussion_done"] is True
    assert body["next_question"]  # asks for something still missing, in Kannada
    assert body["next_field"] in body["missing"]


def test_speech_needs_keys_then_returns_audio(client, monkeypatch):
    h = login(client, "DEMO-CRP-G1")
    r = client.post(f"{API}/speech", json={"text": "ನಮಸ್ಕಾರ", "language": "kn"}, headers=h)
    assert r.status_code == 503
    monkeypatch.setattr("app.services.speech.speak", lambda text, lang: (b"RIFFaudio", "audio/wav"))
    r = client.post(f"{API}/speech", json={"text": "ನಮಸ್ಕಾರ", "language": "kn"}, headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav" and r.content == b"RIFFaudio"
    assert client.post(f"{API}/speech", json={"text": "x" * 601}, headers=h).status_code == 422


def test_area_reports_stay_inside_the_area(client):
    h = login(client, "DEMO-BRP-A")
    rows = client.get(f"{API}/submissions", params={"mine": "false", "limit": 200}, headers=h).json()
    assert rows and {r["block"] for r in rows} == {"Block A"}
    kn = client.get(f"{API}/submissions", params={"mine": "false", "limit": 200}, headers=login(client, "DEMO-CRP-G1")).json()
    assert kn and all(r["programme_code"] in ("step", "shikshagraha") for r in kn)


def _waiting_in_block_a():
    with SessionLocal() as db:
        brp = db.scalars(select(User).where(User.imis_user_id == "DEMO-BRP-A")).one()
        sub = db.scalars(select(Submission).join(School, School.id == Submission.school_id).where(
            Submission.status == "needs_review", Submission.programme_code == "pbl",
            School.block_code == brp.scope_code, Submission.user_id != brp.id).order_by(Submission.id)).first()
        assert sub is not None
        return sub.id, sub.user_id


def test_review_rules(client):
    sub_id, reporter_id = _waiting_in_block_a()
    brp = login(client, "DEMO-BRP-A")

    detail = client.get(f"{API}/submissions/{sub_id}", headers=brp).json()
    assert detail["can_review"] is True and detail["template_detail"]["fields"]

    # Someone outside the area cannot even see it.
    assert client.get(f"{API}/submissions/{sub_id}", headers=login(client, "DEMO-CRP-G1")).status_code == 404
    # A head teacher sees reports but does not review them.
    ht = login(client, "DEMO-HT-BR")
    if client.get(f"{API}/submissions/{sub_id}", headers=ht).status_code == 200:
        assert client.post(f"{API}/submissions/{sub_id}/review", json={"decision": "approve"}, headers=ht).status_code == 403

    # Rejecting needs a reason.
    r = client.post(f"{API}/submissions/{sub_id}/review", json={"decision": "reject"}, headers=brp)
    assert r.status_code == 422

    # Approve with a correction to a number; the change is recorded.
    data = dict(detail["data"])
    # Lowering the last count never breaks a "not more than" rule (e.g. present <= enrolled).
    field = [f for f in detail["template_detail"]["fields"]
             if f["type"] == "integer" and "min" in f and f["key"] in data and not f.get("show_if")][-1]
    data[field["key"]] = max(field["min"], data[field["key"]] - 1)
    r = client.post(f"{API}/submissions/{sub_id}/review", json={"decision": "approve", "data": data, "note": "Checked by phone"}, headers=brp)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    assert field["key"] in r.json()["changes"]

    again = client.post(f"{API}/submissions/{sub_id}/review", json={"decision": "approve"}, headers=brp)
    assert again.status_code == 409
    history = client.get(f"{API}/submissions/{sub_id}", headers=brp).json()["reviews"]
    assert len(history) == 1 and history[0]["by_role"] == "brp"


def test_nobody_reviews_their_own_report(client):
    h = login(client, "DEMO-CRP-G1")
    school = _crp_school(client, h)
    body = {"template_code": "step_crp_visit", "programme_code": "step", "school_id": school, "channel": "voice",
            "data": {"visit_date": "2026-12-08", "classrooms_observed": 0, "hm_discussion_done": False}}
    sub = client.post(f"{API}/submissions", json=body, headers=h).json()
    assert sub["status"] == "needs_review"
    r = client.post(f"{API}/submissions/{sub['id']}/review", json={"decision": "approve"}, headers=h)
    assert r.status_code == 403


def test_choice_labels_come_in_the_users_language(client):
    t = client.get(f"{API}/templates/mip_progress_update", params={"lang": "kn"}, headers=login(client, "DEMO-HT-KA")).json()
    status = next(f for f in t["fields"] if f["key"] == "status")
    assert status["option_texts"]["in_progress"] == "ಪ್ರಗತಿಯಲ್ಲಿದೆ"


def test_upload_size_is_capped(client, monkeypatch):
    monkeypatch.setattr("app.business_logic.capture.MAX_IMAGE_BYTES", 10)
    h = login(client, "DEMO-CRP-G1")
    r = client.post(f"{API}/photos/read", data={"template_code": "step_crp_visit"},
                    files={"photo": ("big.jpg", io.BytesIO(b"\xff" * 100), "image/jpeg")}, headers=h)
    assert r.status_code == 413
