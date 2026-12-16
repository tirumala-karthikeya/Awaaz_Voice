from datetime import date
from pathlib import Path

import yaml

from app.business_logic import flow_engine as fe

SEED = Path(__file__).resolve().parents[1] / "app" / "seed" / "templates"
TODAY = date(2026, 12, 8)


def tpl(code: str) -> dict:
    return yaml.safe_load((SEED / f"{code}.yaml").read_text(encoding="utf-8"))


def test_first_question_is_first_missing_required_field():
    t = tpl("pbl_brp_visit")
    state = fe.evaluate(t, fe.apply_defaults(t, {}, TODAY), "en", TODAY)
    assert state.data["visit_date"] == "2026-12-08"  # default filled, read back later
    assert state.next_field == "grade"
    assert state.next_question.startswith("Which grade")
    assert not state.complete


def test_conditional_question_only_after_its_trigger():
    t = tpl("pbl_brp_visit")
    base = {"visit_date": "2026-12-08", "grade": 7, "subject": "science", "students_enrolled": 41, "students_present": 34}
    s1 = fe.evaluate(t, base, "en", TODAY)
    assert "observation_score" not in s1.missing  # depends on session_observed, not answered yet
    assert "materials_missing" not in s1.missing
    s2 = fe.evaluate(t, {**base, "session_observed": True, "materials_available": False}, "en", TODAY)
    assert {"observation_score", "materials_missing"} <= set(s2.missing)


def test_correction_drops_answers_that_no_longer_apply():
    t = tpl("pbl_brp_visit")
    data = {"visit_date": "2026-12-08", "grade": "7", "subject": "Science", "session_observed": "no",
            "students_enrolled": 40, "students_present": 30, "materials_available": "yes",
            "materials_missing": "chart paper", "observation_score": 3}
    s = fe.evaluate(t, data, "en", TODAY)
    assert s.complete
    assert "materials_missing" not in s.data and "observation_score" not in s.data
    assert s.data["grade"] == 7 and s.data["subject"] == "science"


def test_cross_field_rule_and_range_checks():
    t = tpl("pbl_brp_visit")
    s = fe.evaluate(t, {"students_enrolled": 30, "students_present": 45, "observation_score": 9,
                        "session_observed": True}, "hi", TODAY)
    assert s.errors["students_present"].startswith("उपस्थित")  # message in the user's language
    assert "observation_score" in s.errors
    assert s.next_field in s.errors  # fix errors before asking new questions


def test_multilingual_yes_no_and_relative_dates():
    f_bool = {"key": "x", "type": "boolean"}
    assert fe.coerce(f_bool, "ಹೌದು") is True and fe.coerce(f_bool, "नहीं") is False
    f_date = {"key": "d", "type": "date"}
    assert fe.coerce(f_date, "yesterday", TODAY) == "2026-12-07"
    assert fe.coerce({"key": "m", "type": "month"}, "2026-12-03") == "2026-12"


def test_readback_in_kannada():
    t = tpl("step_crp_visit")
    s = fe.evaluate(t, {"visit_date": "2026-12-08", "classrooms_observed": 3, "observation_score": 3,
                        "hm_discussion_done": True, "action_points": "Daily reading period"}, "kn", TODAY)
    assert s.complete
    assert s.readback.startswith("ನಾನು ದಾಖಲಿಸಿದ್ದು") and "ಹೌದು" in s.readback and s.readback.endswith("ಇದನ್ನು ಪರಿಶೀಲನೆಗೆ ಕಳುಹಿಸಲೇ?")


def test_all_seed_templates_are_valid():
    from app.scripts.load_config import check_template

    for path in SEED.glob("*.yaml"):
        check_template(yaml.safe_load(path.read_text(encoding="utf-8")), {"step", "pbl", "shikshagraha", "missing_millions"})
