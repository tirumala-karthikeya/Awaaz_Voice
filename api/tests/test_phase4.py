"""Phase 4: Ask your data, and programme summaries drafted from the dashboard figures."""
import re
from datetime import date

import pytest
from sqlalchemy import select

from app.business_logic import ask, summaries
from app.core.config import Settings, get_settings
from app.core.db import SessionLocal
from app.core.ratelimit import asks, summary_drafts
from app.models import User
from tests.conftest import END, login

API = "/api/v1"
TO = END.isoformat()


@pytest.fixture(autouse=True)
def _fresh():
    asks.reset()
    summary_drafts.reset()
    ask._CACHE.clear()


@pytest.fixture
def fake_llm(monkeypatch):
    """Sets an AI key and records what the AI is sent; `reply` is what it answers."""
    reply: dict = {"value": {}, "sent": []}

    class Fake:
        def __init__(self, *a, **k):
            self.s = get_settings()

        def chat_json(self, messages, schema, model=None):
            reply["sent"].append({"messages": messages, "schema": schema, "model": model})
            value = reply["value"]
            return value(messages, schema) if callable(value) else value

    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    monkeypatch.setattr("app.routes.ask.OpenRouterClient", Fake)
    monkeypatch.setattr("app.routes.summaries.OpenRouterClient", Fake)
    return reply


def _ask(client, h, **body):
    return client.post(f"{API}/ask", json={"to": TO, **body}, headers=h)


# ---------------------------------------------------------------- Ask


def test_features_say_both_need_the_ai():
    from app.routes.system import features
    f = features()
    assert f["ask_ai"] is False and f["summary_ai"] is False


def test_suggested_questions_work_without_ai(client):
    h = login(client, "DEMO-LEAD")
    for programme in ("all", "step", "pbl", "shikshagraha", "missing_millions"):
        s = client.get(f"{API}/ask/suggestions", params={"programme": programme}, headers=h).json()
        assert s["ai"] is False and s["suggestions"], programme
        for item in s["suggestions"]:
            a = _ask(client, h, programme=programme, plan=item["plan"]).json()
            assert a["kind"] != "none", (programme, item["question"], a["sentence"])
            assert a["ai"] is False and a["sentence"] and a["how"] and a["link"].startswith(f"/dashboard/{programme}/")


def test_a_ranking_is_sorted_and_says_how_it_was_answered(client):
    h = login(client, "DEMO-LEAD")
    a = _ask(client, h, programme="step", plan={"measure": "column:cluster_visits:visited", "order": "lowest"}).json()
    values = [int(r["visited"].rstrip("%")) for r in a["table"]["rows"]]
    assert a["kind"] == "ranking" and values == sorted(values)
    assert [c["key"] for c in a["table"]["columns"]] == ["area", "visited", "status"]
    assert a["sentence"].startswith(f"{a['table']['rows'][0]['area']} is lowest on")
    assert a["how"] == "Cluster & CRP visits: Visited (30 days) by area, the last 90 days, your area, lowest first"
    assert a["link"] == "/dashboard/step/cluster_visits"


def test_figure_trend_and_list_answers(client):
    h = login(client, "DEMO-LEAD")
    fig = _ask(client, h, programme="pbl", plan={"measure": "card:assessments:pbl.assessment_score", "area": "Block A"}).json()
    assert fig["kind"] == "figure" and fig["sentence"].startswith("Average assessment score: ") and "in Block A" in fig["sentence"]
    assert fig["link"] == "/dashboard/pbl/assessments?block=BR-D01-BA"
    trend = _ask(client, h, programme="pbl", plan={"measure": "chart:brp_visits:brp.score_by_month"}).json()
    assert trend["kind"] == "trend" and trend["chart"]["type"] == "line" and " went from " in trend["sentence"]
    lst = _ask(client, h, programme="step", plan={"measure": "follow:stem_labs", "area": "Cluster G1"}).json()
    assert lst["kind"] == "list" and all(r["place"] == "Cluster G1, Block G" for r in lst["follow_up"]["rows"])


def test_a_month_by_month_answer_spans_months_and_keeps_its_unit(client):
    # Found with a real model: "how did attendance change each month?" came back with period "this month".
    h = login(client, "DEMO-LEAD")
    a = _ask(client, h, programme="step", plan={"measure": "chart:indicators:step.learning_attendance", "period": "month"}).json()
    assert a["plan"]["period"] == "90d" and "widened to 90 days" in a["how"]
    assert len(a["chart"]["x"]) > 1 and a["chart"]["unit"] == "%"
    assert re.search(r"Attendance went from [\d.]+% in \w+ \d{4} to [\d.]+% in", a["sentence"])
    score = _ask(client, h, programme="pbl", plan={"measure": "chart:brp_visits:brp.score_by_month"}).json()
    assert score["chart"]["unit"] == "" and "%" not in score["sentence"]


def test_follow_up_lists_say_what_they_cover(client):
    # Found with a real model: "which schools had no PBL session in 3 weeks?" picked the Challenges column.
    with SessionLocal() as db:
        lead = db.scalars(select(User).where(User.imis_user_id == "DEMO-LEAD")).one()
        names = {m.id: m.line() for p in ("pbl", "step", "shikshagraha") for m in ask.catalogue(db, lead, p, END)}
    assert "no PBL session in the last 3 weeks" in names["follow:sessions"] and "(named schools)" in names["follow:sessions"]
    assert set(ask.FOLLOW_HINTS) >= {m.split(":")[1] for m in names if m.startswith("follow:")}


def test_answers_stay_inside_the_persons_area(client):
    h = login(client, "DEMO-BRP-A")
    # Block B is not theirs: the area is ignored and the answer covers only their own block.
    a = _ask(client, h, programme="pbl", plan={"measure": "follow:brp_visits", "area": "Block B"}).json()
    assert "your area" in a["how"] and a["follow_up"]["rows"]
    assert all(r["place"].endswith("Block A") for r in a["follow_up"]["rows"])
    assert _ask(client, h, programme="step", plan={"measure": "card:overview:step.schools"}).status_code == 403


def test_unknown_measure_is_not_guessed(client):
    a = _ask(client, login(client, "DEMO-LEAD"), programme="pbl", plan={"measure": "card:sessions:students_names"}).json()
    assert a["kind"] == "none" and "do not count" in a["sentence"]


def test_typed_question_needs_the_ai(client):
    r = _ask(client, login(client, "DEMO-LEAD"), programme="pbl", question="Which block is weakest?")
    assert r.status_code == 503 and "suggested questions work without it" in r.json()["detail"]


def test_typed_question_sends_names_but_no_data(client, fake_llm):
    fake_llm["value"] = {"measure": "column:brp_visits:score", "order": "lowest", "period": "30d", "area": ""}
    h = login(client, "DEMO-LEAD")
    a = _ask(client, h, programme="pbl", question="Where are classroom observation scores lowest? Call 9876543210").json()
    assert a["ai"] is True and a["kind"] == "ranking" and a["plan"]["period"] == "30d"
    sent = fake_llm["sent"][0]
    prompt = sent["messages"][1]["content"]
    assert ("column:brp_visits:score | BRP visits & observations: Observation score by area "
            "(average classroom observation score, 1 to 4) (compare areas)") in prompt
    assert "9876543210" not in prompt, "phone numbers are masked"
    # Only names go out: no figure from the dashboard is in the prompt.
    d = client.get(f"{API}/dashboard/pbl/overview", params={"from": "2026-11-09", "to": TO}, headers=h).json()
    assert all(c["display"] not in prompt for c in d["cards"] if re.search(r"\d{2,}", c["display"]))
    assert sent["schema"]["properties"]["measure"]["enum"][-1] == "none"


def test_ai_that_finds_nothing_says_so(client, fake_llm):
    fake_llm["value"] = {"measure": "none", "order": "none", "period": "90d", "area": ""}
    a = _ask(client, login(client, "DEMO-LEAD"), programme="pbl", question="What is Asha's phone number?").json()
    assert a["kind"] == "none" and a["ai"] is True


# ---------------------------------------------------------------- Summaries

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _create(client, h, **body):
    return client.post(f"{API}/summaries", json={"programme": "pbl", "period": "last_month", "to": TO, **body}, headers=h)


def test_summary_without_ai_is_written_from_the_figures(client):
    h = login(client, "DEMO-LEAD")
    r = _create(client, h, area="Block A")
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["writer"] == "figures" and s["status"] == "draft" and s["sample_data"] is True
    assert s["title"] == "PBL summary, Block A, 1–30 Nov 2026" and s["period"] == {"from": "2026-11-01", "to": "2026-11-30"}
    assert [x["key"] for x in s["sections"]] == ["overview", "sessions", "brp_visits", "assessments"]
    for sec in s["sections"]:
        assert sec["body"] and sec["source"] == "figures" and sec["facts"]
        assert summaries.numbers(sec["body"]) <= summaries.numbers(" ".join(sec["facts"]))
    assert any("Block A" in f for f in s["sections"][0]["facts"]) or "Block A" in s["title"]


def test_summary_edit_check_reopen_download_delete(client):
    h = login(client, "DEMO-LEAD")
    s = _create(client, h).json()
    url = f"{API}/summaries/{s['id']}"
    assert [x["id"] for x in client.get(f"{API}/summaries", headers=h).json()][0] == s["id"]
    e = client.patch(url, json={"sections": [{"key": "sessions", "body": "Sessions went well."}]}, headers=h).json()
    edited = next(x for x in e["sections"] if x["key"] == "sessions")
    assert edited["body"] == "Sessions went well." and edited["edited"] is True
    assert client.patch(url, json={"sections": [{"key": "nope", "body": "x"}]}, headers=h).status_code == 422
    assert client.post(f"{url}/check", headers=h).json()["status"] == "checked"
    assert client.patch(url, json={"title": "New"}, headers=h).status_code == 409
    md = client.get(f"{url}/markdown", headers=h)
    assert md.headers["content-type"].startswith("text/markdown") and md.text.startswith(f"# {s['title']}")
    assert "## Sessions\n\nSessions went well." in md.text and "checked on" in md.text and "Sample data" in md.text
    assert client.post(f"{url}/reopen", headers=h).json()["status"] == "draft"
    # Someone else cannot read it.
    assert client.get(url, headers=login(client, "DEMO-BRP-A")).status_code == 404
    assert client.delete(url, headers=h).status_code == 204
    assert client.get(url, headers=h).status_code == 404


def test_summary_rules(client):
    assert _create(client, login(client, "DEMO-T-BR")).status_code == 403
    h = login(client, "DEMO-BRP-A")
    assert _create(client, h, area="Block B").status_code == 422
    assert _create(client, h, programme="step").status_code == 403
    assert _create(client, h, period="forever").status_code == 422
    # With no area chosen, a BRP's title still names their block; a lead's says "all your schools".
    assert _create(client, h).json()["title"] == "PBL summary, Block A, 1–30 Nov 2026"
    assert _create(client, login(client, "DEMO-LEAD")).json()["title"].startswith("PBL summary, all your schools")
    s = _create(client, h, area="Cluster A2").json()
    follow = [f for sec in s["sections"] for f in sec["facts"] if "Cluster" in f and "(" in f]
    assert follow and all("Cluster A2, Block A" in f for f in follow)


def test_ai_summary_keeps_only_sections_whose_numbers_check_out(client, fake_llm):
    def reply(messages, schema):
        keys = schema["properties"]["sections"]["items"]["properties"]["key"]["enum"]
        # The first section invents a number; the others copy a fact word for word.
        user = messages[1]["content"]
        out = []
        for i, k in enumerate(keys):
            block = user.split(f"[{k}]")[1].split("\n\n[")[0]
            first_fact = block.split("\n* ")[1].split("\n")[0]
            out.append({"key": k, "body": "Attendance rose to 99.5%." if i == 0 else first_fact})
        return {"sections": out}
    fake_llm["value"] = reply
    h = login(client, "DEMO-LEAD")
    s = _create(client, h).json()
    assert s["writer"] == "ai" and s["model"] == get_settings().model_report
    first, rest = s["sections"][0], s["sections"][1:]
    assert first["source"] == "figures" and "not in the figures" in first["note"]
    assert all(x["source"] == "ai" for x in rest)
    prompt = fake_llm["sent"][0]["messages"][1]["content"]
    with SessionLocal() as db:
        names = [u.name for u in db.scalars(select(User).where(User.role.in_(("teacher", "brp", "crp"))).limit(200))]
    assert not any(n in prompt for n in names), "people's names never go to the AI"


def test_a_real_number_with_the_wrong_meaning_is_caught():
    # Found with a real model: "Assessments recorded: 76" came back as "recorded for 76 schools".
    facts = ["69% average score in PBL project assessments this period. 12% of the 2,889 students assessed scored below 40%.",
             "Assessments recorded: 76 (in selected period)", "Schools with an assessment: 55 of 96 (57% of PBL schools)",
             "Labs with an equipment problem: 4 (at their latest session)",
             "Govt. Middle School A1-12 (Cluster A1, Block A): Observation score 2 of 4 at the last visit"]
    assert summaries.misattributed("Assessments were recorded for 76 schools, with 55 of 96 schools taking part.", facts) == ["76 schools"]
    assert summaries.misattributed("Three labs reported a problem.", facts) == ["3 labs reported a"], "spelled-out numbers are checked"
    ok = ("12% of the 2,889 students assessed scored below 40%. 76 assessments were recorded and 55 of 96 schools had one. "
          "Four labs reported a problem. Govt. Middle School A1-12 scored 2 of 4.")
    assert summaries.misattributed(ok, facts) == []
    assert summaries.numbers("Four labs and twelve schools") == {"4", "12"}


def test_a_list_run_into_one_line_is_split():
    body = "Needs support: - Govt. School G1-04, low score - Govt. School G1-07\n- A school already on its own line"
    assert summaries.tidy(body).splitlines() == [
        "Needs support:", "", "- Govt. School G1-04, low score", "- Govt. School G1-07", "- A school already on its own line"]
    # The next list started on the last item's line.
    assert summaries.tidy("- Govt. Higher Primary School G1-15. Schools to follow up:\n- G1-05").splitlines() == [
        "- Govt. Higher Primary School G1-15.", "", "Schools to follow up:", "", "- G1-05"]


def test_listed_items_must_be_schools_from_the_section():
    # Found with a real model: blocks marked Watch were listed under "Schools to follow up".
    facts = ["Blocks marked Watch: Block I, Block J",
             "Schools marked Needs support: Govt. Higher Primary School G1-04, Govt. Higher Primary School G1-07",
             "Govt. Middle School A1-12 (Cluster A1, Block A): Observation score 2 of 4 at the last visit"]
    body = "Some text.\n\n- Govt. Middle School A1-12: Observation score 2 of 4\n- Govt. Higher Primary School G1-07"
    assert summaries.unlisted(body, facts) == []
    assert summaries.unlisted("Follow up:\n- Block I\n- School A1-12: low score", facts) == ["Block I", "School A1-12: low score"]


def test_monthly_figures_keep_their_unit(client):
    s = _create(client, login(client, "DEMO-LEAD"), programme="step", period="90d").json()
    facts = " | ".join(f for sec in s["sections"] for f in sec["facts"])
    assert re.search(r"Attendance: [\d.]+% in \w+ \d{4}, [\d.]+% in", facts)
    assert re.search(r"Observation score: [\d.]+ in \w+ \d{4}", facts), "scores out of 4 have no % sign"


def test_ai_failure_falls_back_to_the_figures(client, fake_llm):
    from app.services.errors import ProviderError

    def boom(messages, schema):
        raise ProviderError("openrouter", 502, "bad gateway")
    fake_llm["value"] = boom
    s = _create(client, login(client, "DEMO-LEAD")).json()
    assert s["writer"] == "figures" and all("did not answer" in x["note"] for x in s["sections"])


def test_period_ranges():
    today = date(2026, 12, 8)
    assert ask.period_range("last_month", today) == (date(2026, 11, 1), date(2026, 11, 30))
    assert ask.period_range("month", today) == (date(2026, 12, 1), today)
    assert ask.period_range("30d", today) == (date(2026, 11, 9), today)


def test_a_greeting_gets_help_not_a_refusal(client, fake_llm):
    # Found in the demo: "Hi, how can you help me?" got "The dashboards do not count that".
    fake_llm["value"] = {"measure": "none", "order": "none", "period": "90d", "area": "", "about": "help"}
    a = _ask(client, login(client, "DEMO-LEAD"), programme="step", question="Hi, how can you help me?").json()
    assert a["kind"] == "none" and a["sentence"].startswith("Hello.") and "schools need follow-up" in a["sentence"]
    assert "“Which blocks have the lowest CRP visit coverage?”" in a["sentence"]
    assert fake_llm["sent"][0]["schema"]["properties"]["about"]["enum"] == ["data", "help", "other"]
    fake_llm["value"] = {"measure": "none", "order": "none", "period": "90d", "area": "", "about": "other"}
    b = _ask(client, login(client, "DEMO-LEAD"), programme="step", question="What is the weather?").json()
    assert "do not count that" in b["sentence"] and "list schools to follow up" in b["sentence"]


def test_someone_who_sends_no_reports_is_told_who_does(client):
    h = login(client, "DEMO-LEAD")
    assert client.get(f"{API}/templates", params={"programme": "step"}, headers=h).json() == []
    s = client.get(f"{API}/templates/senders", params={"programme": "step"}, headers=h).json()
    visit = next(t for t in s["report_types"] if "crp" in t["roles"])
    assert visit["name"] and s["try_as"]
    assert all(u["role"] in {r for t in s["report_types"] for r in t["roles"]} for u in s["try_as"])
    assert any("CRP - Cluster G1" in u["label"] for u in s["try_as"])
    assert client.get(f"{API}/templates/senders", params={"programme": "pbl"}, headers=login(client, "DEMO-CRP-G1")).status_code == 403


def test_a_voice_that_is_not_set_up_falls_back_to_one_that_is():
    # Found in the demo: ElevenLabs had no usable voice, so Hindi and English questions were not read aloud.
    from app.core.config import Settings
    s = Settings(_env_file=None, sarvam_api_key="s", elevenlabs_api_key="", elevenlabs_voice_id="")
    assert {lang: s.tts_provider(lang) for lang in ("en", "hi", "kn", "te")} == dict.fromkeys(("en", "hi", "kn", "te"), "sarvam")
    full = Settings(_env_file=None, sarvam_api_key="s", elevenlabs_api_key="e", elevenlabs_voice_id="v")
    assert full.tts_provider("hi") == "elevenlabs" and full.tts_provider("kn") == "sarvam"
    none = Settings(_env_file=None, sarvam_api_key="", elevenlabs_api_key="", elevenlabs_voice_id="")
    assert not none.tts_ready(none.tts_provider("en"))


def test_live_call_speech_chains():
    """The live call's ears and voices, first choice first: what the agent uses and what the start check asks for."""
    keys = {"deepgram_api_key": "", "sarvam_api_key": "", "elevenlabs_api_key": "", "elevenlabs_voice_id": ""}

    def s(**k):
        return Settings(_env_file=None, **{**keys, **k})

    both = s(sarvam_api_key="s", deepgram_api_key="d")
    assert both.live_stt_chain("en") == ["sarvam", "deepgram"] and both.live_stt_chain("kn") == ["sarvam"]
    assert both.live_stt_chain("hi", any_language=False) == ["deepgram", "sarvam"]
    # Sarvam alone hears English: the call must not wait for a Deepgram key it would never use.
    assert s(sarvam_api_key="s").live_stt_chain("en") == ["sarvam"]
    assert s(deepgram_api_key="d").live_stt_chain("kn") == []  # Kannada is routed to Sarvam; Deepgram is no backup
    assert s(deepgram_api_key="d", stt_routing="kn:deepgram").live_stt_chain("kn") == ["deepgram"]  # unless routed
    assert s(openrouter_api_key="o", stt_routing="en:openrouter").live_stt_chain("en") == []  # cannot stream

    voices = s(sarvam_api_key="s", elevenlabs_api_key="e", elevenlabs_voice_id="v", tts_routing="en:sarvam")
    assert voices.live_tts_chain("en") == ["sarvam", "elevenlabs"]
    assert voices.live_tts_chain("hi") == ["elevenlabs", "sarvam"]  # the default routing
    assert voices.live_tts_chain("kn") == ["sarvam"]
    assert s(elevenlabs_api_key="e").live_tts_chain("en") == []  # a key without a voice is not a voice


def test_elevenlabs_voices_per_language():
    s = Settings(_env_file=None, elevenlabs_api_key="e", elevenlabs_voice_id="", elevenlabs_voices="hi:H, en:E")
    assert s.elevenlabs_voice("hi") == "H" and s.elevenlabs_voice("en") == "E" and s.elevenlabs_voice("ta") == ""
    assert s.tts_ready("elevenlabs", "hi") and not s.tts_ready("elevenlabs", "ta")
    fallback = Settings(_env_file=None, elevenlabs_api_key="e", elevenlabs_voice_id="D", elevenlabs_voices="hi:H")
    assert fallback.elevenlabs_voice("en") == "D" and fallback.elevenlabs_voice("hi") == "H"


def test_live_call_is_offered_with_sarvam_alone(monkeypatch):
    """English and Hindi calls used to need a Deepgram key, though Sarvam does the listening."""
    from app.routes import system
    monkeypatch.setattr(system, "livekit_reachable", lambda s: True)
    s = Settings(_env_file=None, livekit_url="ws://x", livekit_api_key="k", livekit_api_secret="s", openrouter_api_key="o",
                 sarvam_api_key="s", deepgram_api_key="", elevenlabs_api_key="", elevenlabs_voice_id="")
    assert all(system.live_call_ready(lang, s) for lang in ("en", "hi", "kn", "te"))
    no_voice = Settings(_env_file=None, livekit_url="ws://x", livekit_api_key="k", livekit_api_secret="s",
                        openrouter_api_key="o", sarvam_api_key="", deepgram_api_key="d", elevenlabs_api_key="",
                        elevenlabs_voice_id="")
    assert not system.live_call_ready("en", no_voice)  # it could hear, but not speak


def test_languages_are_read_from_the_script_and_requests_to_switch():
    from app.business_logic.languages import script_language, wants_language
    assert [script_language(t) for t in ("ఎన్ని", "ಎಷ್ಟು", "कितने", "How many")] == ["te", "kn", "hi", "en"]
    assert wants_language("can you talk in Telugu") == "te"
    assert wants_language("నౌ వెయిటింగ్, నేను తెలుగులో మాట్లాడాలనుకుంటున్నాను.") == "te"
    assert wants_language("ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಿ") == "kn" and wants_language("हिंदी में बात करो") == "hi"
    assert wants_language("The class was in Kannada medium") is None and wants_language("three") is None
    # short enough that a language name can only be a request, even when the asking words are misheard
    assert wants_language("Katak in Telugu?") == "te" and wants_language("తెలుగులో") == "te"
    assert wants_language("English please") == "en" and wants_language("Telugu or Kannada") is None


def test_an_answer_comes_back_in_the_questions_language_with_the_same_figures():
    from app.business_logic.ask import translate
    def llm(text):
        return lambda messages, schema: {"text": text}
    english = "Waiting for review: 201, in your area, the last 90 days."
    assert translate(english, "te", llm("సమీక్ష కోసం వేచి ఉన్నవి: 201, మీ ప్రాంతంలో, గత 90 రోజులు.")).startswith("సమీక్ష")
    assert translate(english, "te", llm("సమీక్ష కోసం వేచి ఉన్నవి: 210, గత 90 రోజులు.")) is None  # a figure changed
    assert translate(english, "te", llm("Waiting for review: 201, the last 90 days.")) is None  # not translated
    assert translate(english, "en", llm("x")) is None
