from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import School
from tests.conftest import login

API = "/api/v1"
PERIOD = {"from": "2026-09-10", "to": "2026-12-08"}


def test_bootstrap_loaded_everything(seeded):
    assert seeded["config"] == {"programmes": 4, "templates": 7}
    assert seeded["imis"]["schools"] == 840
    assert seeded["demo_logins"] == 9
    assert seeded["sample"]["rejected"] == 0 and seeded["sample"]["loaded"] > 5000


def test_requires_login(client):
    assert client.get(f"{API}/programmes").status_code == 401
    assert client.get(f"{API}/programmes", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_two_level_navigation(client):
    lead = client.get(f"{API}/programmes", headers=login(client, "DEMO-PL-KA")).json()
    assert lead["show_programme_tabs"] is True
    assert [p["code"] for p in lead["programmes"]] == ["all", "step", "shikshagraha", "missing_millions"]
    step = lead["programmes"][1]
    assert [v["name"] for v in step["views"]] == ["Overview", "Indicators", "Improvement projects (MIP)",
                                                  "Cluster & CRP visits", "STEM labs"]
    teacher = client.get(f"{API}/programmes", headers=login(client, "DEMO-T-BR")).json()
    assert teacher["show_programme_tabs"] is False
    assert [p["code"] for p in teacher["programmes"]] == ["pbl"]


def test_all_programmes_counts_each_school_once(client):
    d = client.get(f"{API}/dashboard/all/overview", params=PERIOD, headers=login(client, "DEMO-LEAD")).json()
    schools = next(c for c in d["cards"] if c["key"] == "common.schools")
    assert schools["value"] == 840  # though 1,200+ programme memberships exist
    assert sum(r["schools"] for r in d["table"]["rows"]) > 840


def test_scope_limits_what_a_brp_sees(client):
    h = login(client, "DEMO-BRP-A")
    d = client.get(f"{API}/dashboard/pbl/overview", params=PERIOD, headers=h).json()
    # one block in scope, so the table starts a level down, at its clusters
    assert d["table"]["level"] == "cluster" and d["table"]["title"] == "Clusters in Block A"
    assert {r["area"] for r in d["table"]["rows"]} == {f"Cluster A{i}" for i in range(1, 6)}
    assert client.get(f"{API}/dashboard/step/overview", params=PERIOD, headers=h).status_code == 403
    geo = client.get(f"{API}/geography", params={"programme": "pbl"}, headers=h).json()
    assert [b["name"] for b in geo["blocks"]] == ["Block A"]
    assert len(geo["clusters"]) == 5 and {c["block"] for c in geo["clusters"]} == {geo["blocks"][0]["code"]}


def test_programme_dashboards_have_their_own_content(client):
    h = login(client, "DEMO-LEAD")
    pbl = client.get(f"{API}/dashboard/pbl/overview", params=PERIOD, headers=h).json()
    step = client.get(f"{API}/dashboard/step/overview", params=PERIOD, headers=h).json()
    assert pbl["cards"][0]["label"] == "Schools running PBL" and pbl["sample_data"] is True
    assert step["cards"][0]["label"] == "STEP schools"
    assert {c["type"] for c in pbl["charts"]} == {"bar", "line"}
    assert pbl["headline"]["card_key"] == "pbl.schools_running" and " of 520" in pbl["headline"]["figure"]
    mm = client.get(f"{API}/dashboard/missing_millions/overview", params=PERIOD, headers=h).json()
    assert "still being designed" in mm["headline"]["note"]
    empty = client.get(f"{API}/dashboard/missing_millions/overview", params=PERIOD, headers=h).json()
    assert empty["attention"] is None and empty["message"] == ""
    assert client.get(f"{API}/dashboard/pbl/nope", headers=h).status_code == 404


def test_templates_follow_role_and_programme(client):
    brp = {t["code"] for t in client.get(f"{API}/templates", headers=login(client, "DEMO-BRP-A")).json()}
    assert brp == {"pbl_brp_visit", "mip_progress_update"}
    kn = client.get(f"{API}/templates/step_crp_visit", headers=login(client, "DEMO-CRP-G1")).json()
    assert kn["opening"].startswith("ನಿಮ್ಮ ಶಾಲಾ ಭೇಟಿಯ")  # user's language (Kannada)


def test_form_submission_end_to_end(client):
    h = login(client, "DEMO-BRP-A")
    school = client.get(f"{API}/schools", params={"programme": "pbl"}, headers=h).json()[0]
    body = {"template_code": "pbl_brp_visit", "programme_code": "pbl", "school_id": school["id"], "channel": "form",
            "data": {"grade": 7, "subject": "science", "session_observed": "yes", "observation_score": 3,
                     "students_enrolled": 41, "students_present": 34, "materials_available": "no"}}
    r = client.post(f"{API}/submissions", json=body, headers=h)
    assert r.status_code == 422 and r.json()["detail"]["missing"] == ["materials_missing"]
    body["data"]["materials_missing"] = "chart paper"
    r = client.post(f"{API}/submissions", json=body, headers=h)
    assert r.status_code == 201 and r.json()["status"] == "submitted"
    mine = client.get(f"{API}/submissions", headers=h).json()
    assert mine[0]["id"] == r.json()["id"]
    # AI-filled reports wait for a human check
    body["channel"] = "voice"
    assert client.post(f"{API}/submissions", json=body, headers=h).json()["status"] == "needs_review"


def test_cannot_report_outside_scope(client):
    with SessionLocal() as db:
        other = db.scalars(select(School).where(School.block_code.like("%-BF"))).first()
    body = {"template_code": "pbl_brp_visit", "programme_code": "pbl", "school_id": other.id,
            "data": {"grade": 7, "subject": "maths", "session_observed": False, "students_enrolled": 30,
                     "students_present": 20, "materials_available": True}}
    assert client.post(f"{API}/submissions", json=body, headers=login(client, "DEMO-BRP-A")).status_code == 403


def test_flow_turn_without_ai(client, monkeypatch):
    h = login(client, "DEMO-BRP-A")
    first = client.post(f"{API}/flow/pbl_brp_visit/turn", json={}, headers=h).json()
    assert first["next_question"].startswith("अपने स्कूल विज़िट")  # Hindi opening question
    # without an OpenRouter key the AI step reports itself as not configured
    r = client.post(f"{API}/flow/pbl_brp_visit/turn", json={"utterance": "class 7 science"}, headers=h)
    assert r.status_code == 503

    from app.business_logic import extraction
    monkeypatch.setattr(extraction, "extract", lambda tpl, text, lang, known=None, **kw: {**(known or {}), "grade": 7, "subject": "science"})
    r = client.post(f"{API}/flow/pbl_brp_visit/turn", json={"utterance": "class 7 science"}, headers=h).json()
    assert r["data"]["grade"] == 7 and r["next_field"] == "session_observed"


def test_ai_turns_are_rate_limited(client, monkeypatch):
    from app.business_logic import extraction
    from app.core.ratelimit import ai_turns

    ai_turns.reset()
    monkeypatch.setattr(extraction, "extract", lambda tpl, text, lang, known=None, **kw: dict(known or {}))
    h = login(client, "DEMO-HT-BR")
    codes = [client.post(f"{API}/flow/pbl_session_log/turn", json={"utterance": "class 7"}, headers=h).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
    ai_turns.reset()


def test_errors_do_not_leak_internals(client):
    r = client.get(f"{API}/dashboard/pbl/overview", params={"from": "2026-12-08", "to": "2026-01-01"}, headers=login(client, "DEMO-LEAD"))
    assert r.status_code == 422 and "Traceback" not in r.text
    assert client.get("/health").headers["x-content-type-options"] == "nosniff"


def test_bootstrap_adds_sample_reports_for_a_new_template_only(seeded):
    from sqlalchemy import delete, func, select

    from app.core.db import SessionLocal
    from app.models import Submission
    from app.scripts import bootstrap

    with SessionLocal() as db:
        before = db.scalar(select(func.count(Submission.id)))
        n = db.scalar(select(func.count(Submission.id)).where(Submission.template_code == "pbl_assessment"))
        db.execute(delete(Submission).where(Submission.template_code == "pbl_assessment"))
        db.commit()
    out = bootstrap.run()
    assert out["sample_added"]["templates"] == ["pbl_assessment"] and out["sample_added"]["loaded"] == n
    with SessionLocal() as db:
        assert db.scalar(select(func.count(Submission.id))) == before
    assert "sample_added" not in bootstrap.run()
