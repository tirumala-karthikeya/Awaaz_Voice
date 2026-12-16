"""Plain answers read without the LLM (app.business_logic.short_answers), and everything else left to it."""
from pathlib import Path

import pytest
import yaml

from app.business_logic import extraction
from app.business_logic.short_answers import read

TEMPLATES = Path(__file__).resolve().parents[1] / "app" / "seed" / "templates"


def tpl(code: str) -> dict:
    return yaml.safe_load((TEMPLATES / f"{code}.yaml").read_text())


CRP, CHECKIN, LAB, SESSION = (tpl(c) for c in ("step_crp_visit", "step_indicator_checkin", "step_stem_lab_log",
                                                "pbl_session_log"))

READ = [  # (template, field just asked, what was said, value)
    (CRP, "classrooms_observed", "3", 3),
    (CRP, "classrooms_observed", "three.", 3),
    (CRP, "classrooms_observed", "I observed 3 classrooms", 3),
    (CRP, "classrooms_observed", "twenty five", 25),
    (CRP, "classrooms_observed", "twenty-five", 25),
    (CRP, "classrooms_observed", "मैंने तीन कक्षाएँ देखीं", 3),
    (CRP, "classrooms_observed", "३", 3),
    (CRP, "classrooms_observed", "ಮೂರು ತರಗತಿಗಳು", 3),         # a different ending from the question's word
    (CRP, "classrooms_observed", "మూడు తరగతులు చూశాను", 3),
    (CRP, "observation_score", "3", 3),
    (CRP, "hm_discussion_done", "yes", True),
    (CRP, "hm_discussion_done", "No.", False),
    (CRP, "hm_discussion_done", "हाँ हुई", True),
    (CRP, "hm_discussion_done", "जी नहीं", False),
    (CRP, "hm_discussion_done", "ಹೌದು ನಡೆಯಿತು", True),
    (CRP, "hm_discussion_done", "లేదు", False),
    (CHECKIN, "leadership_goal_status", "not started", "not_started"),
    (CHECKIN, "leadership_goal_status", "In progress.", "in_progress"),
    (LAB, "grade", "7", 7),
    (LAB, "grade", "class 7", 7),
    (LAB, "grade", "7th", 7),
    (SESSION, "subject", "science", "science"),
    (SESSION, "subject", "गणित", "maths"),
    (SESSION, "stage", "investigation", "investigation"),
]

LEFT_TO_THE_LLM = [
    (CRP, "classrooms_observed", "three, no four"),           # a correction
    (CRP, "classrooms_observed", "about 3"),                  # a hedge
    (CRP, "classrooms_observed", "दो-तीन"),                   # "two or three"
    (CRP, "classrooms_observed", "3 and the HM was absent"),  # more than the answer
    (CRP, "observation_score", "3 out of 4"),                 # two numbers
    (CRP, "hm_discussion_done", "okay"),                      # not a clear yes
    (CRP, "hm_discussion_done", "yes but only briefly"),
    (CRP, "hm_discussion_done", "no yes"),
    (CRP, "action_points", "yes"),                            # free text: always the LLM
    (CRP, "follow_up_date", "tomorrow"),                      # dates: always the LLM
    (CRP, "support_needed", "teacher training"),              # multiple choice: always the LLM
    (CHECKIN, "leadership_goal_status", "started"),           # "not started" or "in progress"?
    (LAB, "grade", "4"),                                      # not one of the grades
    (CRP, "classrooms_observed", ""),
    (CRP, "classrooms_observed", "one two three four five six seven eight nine"),  # too long to be plain
]


@pytest.mark.parametrize(("template", "asked", "said", "value"), READ)
def test_plain_answers_are_read_directly(template, asked, said, value):
    assert read(template, asked, said) == {asked: value}


@pytest.mark.parametrize(("template", "asked", "said"), LEFT_TO_THE_LLM)
def test_anything_else_is_left_to_the_llm(template, asked, said):
    assert read(template, asked, said) is None


def test_no_question_means_no_shortcut():
    """A voice note answers no particular question, so a lone number cannot be placed."""
    assert read(CRP, None, "3") is None and read(CRP, "no_such_field", "3") is None


def test_the_tap_to_answer_call_skips_the_llm_too():
    def llm(messages, schema):
        raise AssertionError("the LLM was called for a plain answer")
    known = {"visit_date": "2026-12-14"}
    filled = extraction.extract(CRP, "three", "en", known=known, llm=llm, asked="classrooms_observed")
    assert filled == {**known, "classrooms_observed": 3}
    calls = []
    extraction.extract(CRP, "three and a half maybe", "en", known=known,
                       llm=lambda m, s: calls.append(m) or {}, asked="classrooms_observed")
    assert len(calls) == 1  # not plain: read by the LLM as before


# ------------------------------------------------------------------ dates only when a day is named

@pytest.mark.parametrize(("said", "named"), [
    ("we will come again next month", False), ("अगले महीने फिर आएँगे", False), ("ಮುಂದಿನ ತಿಂಗಳು", False),
    ("వచ్చే నెల", False), ("soon", False), ("next week", False),
    ("on the 15th", True), ("15 जनवरी को", True), ("पंद्रह तारीख को", True), ("next Monday", True),
    ("कल आएँगे", True), ("ನಾಳೆಗೆ ಬರುತ್ತೇವೆ", True), ("రేపు వస్తాం", True),
])
def test_what_counts_as_naming_a_day(said, named):
    from app.business_logic.extraction import names_a_day
    assert names_a_day(said) is named


def test_a_date_from_next_month_is_left_empty():
    """Found in a Hindi call: "अगले महीने फिर आएँगे" (we'll come again next month) became a follow-up date."""
    known = {"visit_date": "2026-12-14", "hm_discussion_done": True}
    guess = {"action_points": "पुस्तकालय शुरू करेंगे", "follow_up_date": "2027-01-14", "visit_date": "2026-12-14"}
    filled = extraction.extract(CRP, "पुस्तकालय शुरू करेंगे, अगले महीने फिर आएँगे", "hi", known=known,
                                llm=lambda m, s: dict(guess), asked="action_points")
    assert "follow_up_date" not in filled and filled["action_points"] == "पुस्तकालय शुरू करेंगे"
    assert filled["visit_date"] == "2026-12-14"  # a date already known stays
    named = extraction.extract(CRP, "15 जनवरी को फिर आएँगे", "hi", known=known,
                               llm=lambda m, s: {"follow_up_date": "2027-01-15"}, asked="follow_up_date")
    assert named["follow_up_date"] == "2027-01-15"


def test_the_ai_is_told_vague_times_are_not_dates():
    system = extraction.build_messages(CRP, "...", "en")[0]["content"]
    assert "only when the speaker names a specific day" in system and "'next month'" in system
