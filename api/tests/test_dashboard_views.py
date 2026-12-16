"""Phase 3: every programme tab has its own view, drilling block -> cluster -> school."""
from pathlib import Path

import pytest
import yaml

from app.business_logic import dashboard
from tests.conftest import login

API = "/api/v1"
PERIOD = {"from": "2026-09-10", "to": "2026-12-08"}
TABS = [("step", "indicators"), ("step", "cluster_visits"), ("step", "stem_labs"), ("step", "mip"), ("pbl", "sessions"),
        ("pbl", "brp_visits"), ("pbl", "assessments"), ("shikshagraha", "mip"), ("shikshagraha", "districts")]


def test_every_builder_in_the_config_exists():
    cfg = yaml.safe_load((Path(dashboard.__file__).parents[1] / "seed" / "programmes.yaml").read_text())
    builders = [v["builder"] for p in cfg["programmes"] for v in p["views"] if "builder" in v]
    assert builders and all(b in dashboard.VIEWS for b in builders)
    tabs = {(p["code"], v["code"]) for p in cfg["programmes"] for v in p["views"] if v["kind"] != "overview"}
    assert tabs == set(TABS), "every non-overview tab has its own view"


@pytest.mark.parametrize(("programme", "view"), TABS)
def test_each_tab_has_its_own_content(client, programme, view):
    d = client.get(f"{API}/dashboard/{programme}/{view}", params=PERIOD, headers=login(client, "DEMO-LEAD")).json()
    assert d["headline"] and d["headline"]["figure"] not in ("", "-")
    assert len(d["cards"]) >= 5 and d["message"] == ""
    assert len(d["charts"]) == 2 and all(c["x"] for c in d["charts"])
    # two colours for categories at most; the 3-step project status scale is ordered, not categorical
    assert all(len(c["series"]) <= 2 for c in d["charts"] if c["type"] != "stacked")
    assert all(len(s["data"]) == len(c["x"]) for c in d["charts"] for s in c["series"])
    assert d["table"]["rows"] and d["table"]["columns"][0]["key"] == "area"
    att = d["attention"]
    assert att["total"] >= len(att["rows"]) > 0
    # each school links to the report that raised it; only "no report at all" has nothing to open
    assert all(r["report_id"] or r["reasons"][0].startswith("No ") for r in att["rows"])
    assert d["latest"]


def test_template_tabs_are_not_generic_counts(client):
    h = login(client, "DEMO-LEAD")
    labels = {v: [c["label"] for c in client.get(f"{API}/dashboard/{p}/{v}", params=PERIOD, headers=h).json()["cards"]] for p, v in TABS}
    assert "Follow-ups overdue" in labels["cluster_visits"]
    assert "Labs with an equipment problem" in labels["stem_labs"]
    assert "Leadership goals moving" in labels["indicators"]
    assert "Students below 40%" in labels["assessments"]
    assert all("Reports" not in v for v in labels.values())


def test_tables_drill_block_cluster_school(client):
    h = login(client, "DEMO-LEAD")
    url = f"{API}/dashboard/step/cluster_visits"
    top = client.get(url, params=PERIOD, headers=h).json()["table"]
    assert top["level"] == "block" and top["title"] == "CRP visits by block"
    block = top["rows"][0]
    mid = client.get(url, params={**PERIOD, "block": block["area_code"]}, headers=h).json()["table"]
    assert mid["level"] == "cluster" and mid["title"] == f"Clusters in {block['area']}"
    cluster = mid["rows"][0]
    low = client.get(url, params={**PERIOD, "block": block["area_code"], "cluster": cluster["area_code"]}, headers=h).json()["table"]
    assert low["level"] == "school" and low["title"] == f"Schools in {cluster['area']}"
    assert "schools" not in [c["key"] for c in low["columns"]]
    assert {r["visited"] for r in low["rows"]} <= {"Yes", "No"}
    # a CRP's own area is one cluster, so the table starts at schools
    crp = client.get(url, params=PERIOD, headers=login(client, "DEMO-CRP-G1")).json()["table"]
    assert crp["level"] == "school" and crp["title"] == "Schools in Cluster G1"


def test_follow_up_list_names_schools_with_reasons(client):
    h = login(client, "DEMO-LEAD")
    stem = client.get(f"{API}/dashboard/step/stem_labs", params=PERIOD, headers=h).json()["attention"]
    assert stem["title"] == "Labs to follow up"
    first = stem["rows"][0]
    assert first["level"] == "bad" and first["reasons"][0].startswith("Equipment problem: ")
    report = client.get(f"{API}/submissions/{first['report_id']}", headers=h).json()
    assert report["data"]["equipment_working"] is False
    levels = [r["level"] for r in client.get(f"{API}/dashboard/pbl/brp_visits", params=PERIOD, headers=h).json()["attention"]["rows"]]
    assert levels == sorted(levels, key=dashboard.LEVEL_RANK.get), "the most serious come first"


def test_follow_up_list_stays_inside_the_area(client):
    d = client.get(f"{API}/dashboard/pbl/sessions", params=PERIOD, headers=login(client, "DEMO-BRP-A")).json()
    assert d["attention"]["rows"] and all(r["place"].endswith("Block A") for r in d["attention"]["rows"])


def test_partial_months_are_labelled(client):
    d = client.get(f"{API}/dashboard/all/overview", params=PERIOD, headers=login(client, "DEMO-LEAD")).json()
    chart = next(c for c in d["charts"] if c["key"] == "all.reports_by_month")
    assert chart["x"][0] == "10–30 Sep" and chart["x"][-1] == "1–8 Dec" and chart["x"][1] == "Oct"


def test_assessment_template_and_sample_data(client):
    h = login(client, "DEMO-T-BR")
    codes = [t["code"] for t in client.get(f"{API}/templates", params={"programme": "pbl"}, headers=h).json()]
    assert "pbl_assessment" in codes
    d = client.get(f"{API}/dashboard/pbl/assessments", params=PERIOD, headers=login(client, "DEMO-LEAD")).json()
    score = next(c for c in d["cards"] if c["key"] == "pbl.assessment_score")
    assert 30 < score["value"] < 90 and d["headline"]["card_key"] == "pbl.assessment_score"


@pytest.mark.parametrize(("programme", "view"), [("all", "overview"), ("step", "overview"), *TABS])
def test_a_dashboard_with_reports_says_so(client, programme, view):
    """has_reports looks at every period: a quiet week is not "no reports yet"."""
    h = login(client, "DEMO-LEAD")
    d = client.get(f"{API}/dashboard/{programme}/{view}", params=PERIOD, headers=h).json()
    assert d["has_reports"] is True and d["report_types"] and d["school_count"] > 0
    far = client.get(f"{API}/dashboard/{programme}/{view}", params={"from": "2020-01-01", "to": "2020-01-31"}, headers=h).json()
    assert far["latest"] == [] and far["has_reports"] is True
