from datetime import date

from app.business_logic import extraction, flow_engine
from tests.test_flow_engine import TODAY, tpl


def test_phone_numbers_are_masked_before_sending():
    text = "Call me on 98450 12345 or +91 9000012345, roll no 12345"
    masked = extraction.mask_phones(text)
    assert "98450" not in masked and "9000012345" not in masked
    assert "12345" in masked.split("roll no")[1]


def test_schema_is_strict_and_skips_photos():
    schema = extraction.json_schema_for(tpl("mip_progress_update"))
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    assert "evidence_photo" not in schema["properties"]
    assert None in schema["properties"]["status"]["enum"]


def test_extract_merges_with_known_values_and_feeds_flow_engine():
    t = tpl("pbl_brp_visit")
    seen = {}

    def fake_llm(messages, schema):
        seen["system"] = messages[0]["content"]
        seen["user"] = messages[1]["content"]
        return {"grade": "7", "subject": "science", "session_observed": True, "observation_score": 3,
                "students_enrolled": 41, "students_present": 34, "materials_available": False,
                "materials_missing": None, "visit_date": None, "support_needed": None, "notes": None}

    known = {"visit_date": "2026-12-08"}
    data = extraction.extract(t, "aaj class 7 science dekha... mera number 9845012345", "hi", known, llm=fake_llm, today=TODAY)
    assert "[phone]" in seen["user"] and "9845012345" not in seen["user"]
    assert "Hindi" in seen["system"] and "2026-12-08" in seen["system"]
    assert data["visit_date"] == "2026-12-08"  # not overwritten by null
    state = flow_engine.evaluate(t, data, "hi", TODAY)
    assert state.missing == ["materials_missing"]  # the AI call would ask this next
    assert state.next_question == "कौन सी सामग्री नहीं थी?"


def test_today_is_used_for_relative_dates():
    msgs = extraction.build_messages(tpl("step_crp_visit"), "visited yesterday", "en", today=date(2026, 1, 5))
    assert "Today is 2026-01-05" in msgs[0]["content"]
