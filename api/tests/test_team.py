"""Team invites and phone + PIN sign-in, end to end through the API."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.ratelimit import pin_logins
from app.models import Invite, User
from tests.conftest import login

API = "/api/v1"
G1 = "KA-D01-BG-C1"     # Cluster G1, Karnataka: STEP and Shikshagraha schools
BLOCK_A = "BR-D01-BA"   # Block A, Bihar: outside the Karnataka lead's area
PIN = "480215"


@pytest.fixture(autouse=True)
def _fresh_limits():
    pin_logins.reset()


def crp_invite(phone: str, **over) -> dict:
    return {"name": "Ravi Kumar", "phone": phone, "role": "crp", "scope_level": "cluster", "scope_code": G1,
            "programmes": ["step"], "language": "kn", **over}


def invite(client, h, body) -> tuple[dict, str]:
    r = client.post(f"{API}/team/invites", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json(), r.json().get("token", "")


def bearer(r) -> dict:
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_a_lead_invites_a_crp_who_sets_a_pin_and_signs_in(client):
    lead = login(client, "DEMO-PL-KA")
    out, token = invite(client, lead, crp_invite("98450 11111"))
    assert out["invite"]["area"] == "Cluster G1" and out["invite"]["status"] == "pending"
    assert out["invite"]["phone"] == "98••••1111", "the number is masked in lists"

    view = client.get(f"{API}/auth/invite/{token}").json()
    assert view["name"] == "Ravi Kumar" and view["role"] == "crp" and view["invited_by"].startswith("Karnataka")
    assert [p["name"] for p in view["programmes"]] == ["STEP"] and view["has_pin"] is False

    weak = client.post(f"{API}/auth/invite/{token}/accept", json={"pin": "123456"})
    assert weak.status_code == 400 and "too easy" in weak.json()["detail"]
    ok = client.post(f"{API}/auth/invite/{token}/accept", json={"pin": PIN})
    assert ok.status_code == 200 and ok.json()["expires_in"] == 30 * 86400
    me = client.get(f"{API}/auth/me", headers=bearer(ok)).json()
    assert me["name"] == "Ravi Kumar" and me["programmes"] == ["step"] and me["scope_label"] == "Cluster G1"
    assert me["can_manage_team"] is False

    assert client.post(f"{API}/auth/invite/{token}/accept", json={"pin": PIN}).status_code == 410, "a link works once"
    signed = client.post(f"{API}/auth/login", json={"phone": "+91 98450-11111", "pin": PIN})
    assert signed.status_code == 200 and signed.json()["user"]["id"] == me["id"]
    assert client.post(f"{API}/auth/login", json={"phone": "9845011111", "pin": "480216"}).status_code == 401

    members = client.get(f"{API}/team/members", params={"programme": "step", "q": "ravi"}, headers=lead).json()
    assert [m["status"] for m in members["members"] if m["id"] == me["id"]] == ["active"]


def test_five_wrong_pins_lock_the_account_for_a_while(client):
    lead = login(client, "DEMO-PL-KA")
    _, token = invite(client, lead, crp_invite("98450 22222", name="Lock Test"))
    client.post(f"{API}/auth/invite/{token}/accept", json={"pin": PIN})
    for _ in range(5):
        assert client.post(f"{API}/auth/login", json={"phone": "9845022222", "pin": "999990"}).status_code == 401
    locked = client.post(f"{API}/auth/login", json={"phone": "9845022222", "pin": PIN})
    assert locked.status_code == 429 and "minutes" in locked.json()["detail"], "even the right PIN waits"
    # an unknown number gets the same answer as a wrong PIN: nothing says which numbers exist
    unknown = client.post(f"{API}/auth/login", json={"phone": "9000000001", "pin": PIN})
    assert unknown.status_code == 401 and unknown.json()["detail"] == client.post(
        f"{API}/auth/login", json={"phone": "9845011111", "pin": "999991"}).json()["detail"]


@pytest.mark.parametrize(("who", "body", "status", "words"), [
    ("DEMO-PL-KA", {"role": "programme_lead", "scope_level": "state", "scope_code": "KA"}, 403, "that role"),
    ("DEMO-PL-KA", {"programmes": ["pbl"]}, 403, "own programmes"),
    ("DEMO-PL-KA", {"role": "brp", "scope_level": "block", "scope_code": BLOCK_A}, 403, "outside"),
    ("DEMO-PL-KA", {"scope_level": "block", "scope_code": "KA-D01-BG"}, 400, "looks after a cluster"),
    ("DEMO-PL-KA", {"phone": "12345"}, 400, "10-digit"),
    ("DEMO-PL-KA", {"name": "  "}, 400, "name"),
    ("DEMO-PL-KA", {"scope_code": "KA-D01-BG-C99"}, 400, "not found"),
    ("DEMO-CRP-G1", {}, 403, "Only admins and programme leads"),
    ("DEMO-LEAD", {}, 403, "Only admins and programme leads"),
])
def test_invites_stay_inside_what_the_inviter_looks_after(client, who, body, status, words):
    r = client.post(f"{API}/team/invites", json={**crp_invite("98450 33333"), **body}, headers=login(client, who))
    assert r.status_code == status and words in r.json()["detail"], r.text


def test_inviting_someone_who_already_signs_in(client):
    lead = login(client, "DEMO-PL-KA")
    _, token = invite(client, lead, crp_invite("98450 44444", name="Meena"))
    client.post(f"{API}/auth/invite/{token}/accept", json={"pin": PIN})
    added = client.post(f"{API}/team/invites", json=crp_invite("9845044444", programmes=["step", "shikshagraha"]), headers=lead)
    assert added.status_code == 201 and added.json()["added"]["name"] == "Meena", "no new link: they are added"
    me = client.post(f"{API}/auth/login", json={"phone": "9845044444", "pin": PIN}).json()["user"]
    assert me["programmes"] == ["step", "shikshagraha"]
    clash = client.post(f"{API}/team/invites", json=crp_invite("9845044444", role="head_teacher", scope_level="school",
                                                               scope_code="KA-G1-001"), headers=lead)
    assert clash.status_code == 409 and "belongs to Meena" in clash.json()["detail"]


def test_a_new_link_replaces_the_old_one_and_cancelling_stops_it(client):
    lead = login(client, "DEMO-PL-KA")
    out, first = invite(client, lead, crp_invite("98450 55555", name="Renew Test"))
    renewed = client.post(f"{API}/team/invites/{out['invite']['id']}/renew", headers=lead).json()
    assert client.get(f"{API}/auth/invite/{first}").status_code == 404
    assert client.get(f"{API}/auth/invite/{renewed['token']}").status_code == 200
    pending = client.get(f"{API}/team/invites", params={"programme": "step"}, headers=lead).json()
    assert out["invite"]["id"] in [i["id"] for i in pending]
    assert client.delete(f"{API}/team/invites/{out['invite']['id']}", headers=lead).status_code == 204
    assert client.get(f"{API}/auth/invite/{renewed['token']}").status_code == 404
    # another lead cannot touch it
    other = client.post(f"{API}/team/invites/{out['invite']['id']}/renew", headers=login(client, "DEMO-PL-BR"))
    assert other.status_code == 404


def test_an_expired_link_says_so(client):
    lead = login(client, "DEMO-PL-KA")
    out, token = invite(client, lead, crp_invite("98450 66666", name="Late"))
    with SessionLocal() as db:
        inv = db.get(Invite, out["invite"]["id"])
        inv.expires_at = inv.expires_at - timedelta(days=30)
        db.commit()
    r = client.get(f"{API}/auth/invite/{token}")
    assert r.status_code == 410 and "expired" in r.json()["detail"]


def test_a_forgotten_pin_gets_a_reset_link_and_old_sessions_end(client):
    lead = login(client, "DEMO-PL-KA")
    _, token = invite(client, lead, crp_invite("98450 77777", name="Forgetful"))
    old = bearer(client.post(f"{API}/auth/invite/{token}/accept", json={"pin": PIN}))
    uid = client.get(f"{API}/auth/me", headers=old).json()["id"]
    reset = client.post(f"{API}/team/members/{uid}/reset-link", headers=lead).json()
    view = client.get(f"{API}/auth/invite/{reset['token']}").json()
    assert view["kind"] == "reset" and view["has_pin"] is True
    new = client.post(f"{API}/auth/invite/{reset['token']}/accept", json={"pin": "739104"})
    assert new.status_code == 200
    assert client.get(f"{API}/auth/me", headers=old).status_code == 401, "the phone with the old PIN is signed out"
    assert client.post(f"{API}/auth/login", json={"phone": "9845077777", "pin": PIN}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"phone": "9845077777", "pin": "739104"}).status_code == 200


def test_out_of_their_last_programme_someone_cannot_sign_in(client):
    lead = login(client, "DEMO-PL-KA")
    _, token = invite(client, lead, crp_invite("98450 88888", name="Leaving"))
    session = bearer(client.post(f"{API}/auth/invite/{token}/accept", json={"pin": PIN}))
    uid = client.get(f"{API}/auth/me", headers=session).json()["id"]
    gone = client.delete(f"{API}/team/members/{uid}/programmes/step", headers=lead).json()
    assert gone["status"] == "inactive"
    assert client.get(f"{API}/auth/me", headers=session).status_code == 401
    assert client.post(f"{API}/auth/login", json={"phone": "9845088888", "pin": PIN}).status_code == 401


def test_a_lead_sees_only_their_own_team(client):
    ka = client.get(f"{API}/team/members", params={"programme": "step"}, headers=login(client, "DEMO-PL-KA")).json()
    assert ka["total"] > 50
    roles = {m["role"] for m in ka["members"]}
    assert roles <= {"brp", "crp", "head_teacher", "teacher"}, "not other leads or leadership"
    assert client.get(f"{API}/team/members", params={"programme": "pbl"}, headers=login(client, "DEMO-PL-KA")).status_code == 403
    areas = client.get(f"{API}/team/areas", params={"level": "cluster", "programme": "step", "q": "G"},
                       headers=login(client, "DEMO-PL-KA")).json()
    assert areas and all(a["code"].startswith("KA-") for a in areas) and areas[0]["within"].startswith("Block")


def test_the_first_admin_comes_from_the_command_line(client):
    from app.scripts.invite_admin import invite_admin

    path = invite_admin("Asha Rao", "98450 99999")
    admin = bearer(client.post(f"{API}{path.replace('/join/', '/auth/invite/')}/accept", json={"pin": PIN}))
    me = client.get(f"{API}/auth/me", headers=admin).json()
    assert me["role"] == "admin" and me["can_manage_team"] is True and set(me["programmes"]) == {"step", "pbl", "shikshagraha"}
    opts = client.get(f"{API}/team/options", headers=admin).json()
    assert "programme_lead" in [r["role"] for r in opts["roles"]]
    lead = client.post(f"{API}/team/invites", headers=admin, json={
        "name": "New Lead", "phone": "9845010101", "role": "programme_lead", "scope_level": "state", "scope_code": "BR",
        "programmes": ["pbl"], "language": "hi"})
    assert lead.status_code == 201 and lead.json()["invite"]["area"] == "Bihar (demo)"
    with SessionLocal() as db:
        assert db.scalars(select(User).where(User.phone == "+919845099999")).one().pin_hash.startswith("scrypt$")
