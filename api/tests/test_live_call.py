"""The live call: what Awaaz says each turn (no LiveKit needed), and the token that starts a call."""
import json

import jwt
import pytest

from app.business_logic import ask_call, confirm, live_call
from app.business_logic.ask_call import AskFlow
from app.business_logic.live_call import CallFlow
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.ratelimit import call_starts
from app.models import Template
from app.routes.reports import as_dict
from app.services.errors import ProviderError, ProviderNotConfigured
from tests.conftest import login

API = "/api/v1"


@pytest.fixture(autouse=True)
def _fresh_limits():
    call_starts.reset()


@pytest.fixture
def visit(client):  # client fixture: the demo database exists
    with SessionLocal() as db:
        return as_dict(db.get(Template, "step_crp_visit"))


def scripted(*replies):
    """An extraction stand-in that returns each reply in turn, merged over what is known."""
    queue = list(replies)

    def extract(template, text, lang, known=None, asked=None):
        extract.calls.append({"text": text, "lang": lang, "asked": asked})
        r = queue.pop(0)
        if isinstance(r, Exception):
            raise r
        return {**(known or {}), **r}
    extract.calls = []
    return extract


def test_opening_then_only_missing_questions(visit):
    flow = CallFlow(visit, "en", extract=scripted({"classrooms_observed": 3}))
    first = flow.opening()
    assert first.say == visit["flow"]["opening"]["en"]
    assert first.state["data"]["visit_date"]  # today, by default

    r = flow.turn("I saw three classrooms")
    assert r.ok and r.heard == "I saw three classrooms"
    assert r.state["data"]["classrooms_observed"] == 3
    assert r.state["next_field"] == "observation_score"  # follow-up, because classrooms > 0
    assert r.say == r.state["next_question"]


DONE = {"classrooms_observed": 2, "observation_score": 3, "hm_discussion_done": False}


def test_a_yes_to_the_read_back_sends_the_report(visit):
    extract = scripted(DONE)
    flow = CallFlow(visit, "hi", extract=extract)
    r = flow.turn("दो कक्षाएँ, स्कोर तीन, चर्चा नहीं हुई")
    assert r.state["complete"] is True and r.say == r.state["readback"]
    assert r.readback and not r.send and not r.message()["send"]
    yes = flow.turn("हाँ, भेज दो।")
    assert yes.send and yes.message()["send"] is True and yes.say == live_call.LINES["sending"]["hi"]
    assert yes.state["data"] == r.state["data"] and len(extract.calls) == 1  # nothing for the AI to read


def test_a_misheard_yes_sends_only_if_it_changes_nothing(visit):
    said = "It's okay. You can separate for review."  # what speech-to-text made of "you can send it for review"
    flow = CallFlow(visit, "en", extract=scripted(DONE, {}))
    flow.turn("two classrooms, score three, no discussion")
    assert flow.turn(said).send
    flow = CallFlow(visit, "en", extract=scripted(DONE, {"observation_score": 2}))
    flow.turn("two classrooms, score three, no discussion")
    r = flow.turn(said)
    assert not r.send and r.readback


def test_a_yes_before_the_report_is_complete_sends_nothing(visit):
    flow = CallFlow(visit, "en", extract=scripted({"classrooms_observed": 3}, {}))
    flow.turn("three classrooms")
    assert not flow.turn("yes").send


def test_anything_but_a_yes_asks_again_and_a_yes_over_the_read_back_too(visit):
    flow = CallFlow(visit, "en", extract=scripted(DONE, {}))
    flow.turn("two classrooms, score three, no discussion")
    no = flow.turn("no, not yet")
    assert not no.send and no.say == live_call.LINES["finish"]["en"]
    # "Okay" said while Awaaz was still reading may only mean "I'm listening".
    cut = flow.turn("okay", cut_short=True)
    assert not cut.send and cut.say == live_call.LINES["finish"]["en"]
    assert flow.turn("yes").send


@pytest.mark.parametrize("said", [
    "Yes, certainly.", "yes", "Okay.", "Send it for review.", "Yes please, go ahead", "That's right.", "Save it please",
    "हाँ", "जी हाँ, भेज दीजिए।", "ಹೌದು", "ಸರಿ, ಕಳುಹಿಸಿ.", "అవును", "సరే, పంపండి.", "అవును, పంపించండి"])
def test_words_that_mean_send(said):
    assert confirm.plain_yes(said)


@pytest.mark.parametrize("said", [
    "", "no", "don't send it", "yes but the score was two", "okay wait", "okay let me think", "send it later", "हाँ, दो",
    "yes 2", "not okay for review", "what happens in the review, okay?", "వద్దు", "बिल्कुल नहीं", "ಬೇಡ",
    "okay, I also met two teachers"])
def test_words_that_do_not_mean_send(said):
    assert not confirm.plain_yes(said) and not confirm.likely_yes(said)


def test_a_yes_in_the_tap_call_is_confirmed(client, monkeypatch):
    from app.business_logic import extraction
    h = login(client, "DEMO-CRP-G1")
    monkeypatch.setattr(extraction, "extract", lambda t, text, lang, known=None, asked=None: {**(known or {}), **(
        {"observation_score": 2} if "two" in text else {})})
    def turn(said):
        r = client.post(f"{API}/flow/step_crp_visit/turn", json={"data": DONE, "utterance": said, "language": "en"}, headers=h)
        assert r.status_code == 200, r.text
        return r.json()
    assert turn("Yes, send it")["confirmed"] is True
    changed = turn("okay, but the score was two")
    assert changed["confirmed"] is False and changed["data"]["observation_score"] == 2


def test_a_correction_after_the_read_back_is_read_back_again(visit):
    done = {"classrooms_observed": 2, "observation_score": 3, "hm_discussion_done": False}
    flow = CallFlow(visit, "en", extract=scripted(done, {"observation_score": 2}))
    flow.turn("two classrooms, score three, no discussion")
    r = flow.turn("actually the score was two")
    assert r.state["data"]["observation_score"] == 2
    assert r.say == r.state["readback"]


@pytest.mark.parametrize("error", [ProviderError("openrouter", 503, "down"), ValueError("bad json"), ProviderNotConfigured("no key")])
def test_an_unreadable_turn_changes_nothing_and_asks_again(visit, error):
    flow = CallFlow(visit, "kn", extract=scripted(error))
    before = flow.opening().state
    r = flow.turn("ಮೂರು ತರಗತಿಗಳು, ಮುಖ್ಯ ಶಿಕ್ಷಕರು ಇರಲಿಲ್ಲ")  # more than a plain number: the AI must read it
    assert not r.ok
    assert r.say == live_call.LINES["busy"]["kn"]
    assert r.state == before


def test_silence_is_not_a_turn(visit):
    flow = CallFlow(visit, "en", extract=scripted())
    r = flow.turn("   ")
    assert r.say == live_call.LINES["again"]["en"] and flow.turns == 0


def test_a_stuck_call_ends(visit):
    flow = CallFlow(visit, "en", extract=scripted(*[{}] * 3), max_turns=2)
    flow.turn("um")
    flow.turn("um")
    r = flow.turn("um")
    assert r.ended and r.say == live_call.LINES["time_up"]["en"]
    assert r.message()["type"] == "turn"


def test_nudges_repeat_the_question_then_check_then_end(visit):
    flow = CallFlow(visit, "hi", extract=scripted())
    question = flow.opening().state["next_question"]
    first, second, last = flow.nudge(1), flow.nudge(2), flow.nudge(3)
    assert first.say == f"{live_call.LINES['nudge_1']['hi']} {question}" and not first.ended
    assert second.say == live_call.LINES["nudge_2"]["hi"] and not second.ended
    assert last.say == live_call.LINES["quiet"]["hi"] and last.ended
    assert last.state["data"] == flow.data  # what was filled in stays on the screen


def test_a_nudge_after_the_read_back_asks_for_a_yes(visit):
    done = {"classrooms_observed": 2, "observation_score": 3, "hm_discussion_done": False}
    flow = CallFlow(visit, "en", extract=scripted(done))
    assert flow.turn("two classrooms, score three, no discussion").state["complete"] is True
    assert flow.nudge(1).say == f"Take your time. {live_call.LINES['finish']['en']}"


def test_every_fixed_line_is_in_every_language():
    for key, texts in live_call.LINES.items():
        assert set(texts) >= {"en", "hi", "kn", "te"}, key
    assert set(live_call.CACHED_LINES) <= set(live_call.LINES)
    assert set(ask_call.CACHED_LINES) <= set(ask_call.LINES)


def test_a_bare_number_answers_the_question_just_asked(visit):
    """In a call people answer "three." It fills the question just asked, read without the AI."""
    extract = scripted()  # would fail if called
    flow = CallFlow(visit, "en", extract=extract)
    first = flow.turn("I observed three classrooms")
    second = flow.turn("three.")
    assert second.state["data"]["classrooms_observed"] == 3 and second.state["data"]["observation_score"] == 3
    assert extract.calls == [] and not first.ai and not second.ai


def test_the_ai_is_told_which_question_a_vague_answer_is_for(visit):
    """An answer that is not plain still goes to the AI, which is told the question just asked."""
    extract = scripted({"classrooms_observed": 3}, {"observation_score": 3})
    flow = CallFlow(visit, "en", extract=extract)
    assert flow.turn("three, no wait, four classrooms").ai
    assert flow.turn("about three I would say").ai
    assert [c["asked"] for c in extract.calls] == ["classrooms_observed", "observation_score"]


def test_the_extraction_prompt_names_the_question_just_asked(visit):
    from app.business_logic.extraction import build_messages
    user = build_messages(visit, "three.", "en", {"classrooms_observed": 3}, asked="observation_score")[1]["content"]
    assert 'Awaaz just asked: "On average, what score from 1 to 4' in user and "(field observation_score)" in user
    assert "Awaaz just asked" not in build_messages(visit, "three.", "en")[1]["content"]  # a voice note: no question


def test_asking_for_telugu_switches_the_call(visit):
    extract = scripted({"classrooms_observed": 3})
    flow = CallFlow(visit, "en", extract=extract)
    flow.turn("I observed three classrooms and met the head teacher")
    r = flow.turn("Can you talk in Telugu?")
    assert r.lang == "te" and r.message()["lang"] == "te"
    question = r.state["next_question"]
    assert r.say == f"{live_call.LINES['switched']['te']} {question}" and "స్కోర్" in question or "1" in question
    assert len(extract.calls) == 1  # a request to switch is not sent to the AI as an answer
    assert flow.nudge(2).say == live_call.LINES["nudge_2"]["te"]


def test_answering_in_telugu_switches_too(visit):
    extract = scripted({"classrooms_observed": 3})
    flow = CallFlow(visit, "en", extract=extract)
    r = flow.turn("మూడు తరగతులు చూశాను, ప్రధానోపాధ్యాయులు సెలవులో ఉన్నారు")
    assert r.lang == "te" and extract.calls[0]["lang"] == "te"
    assert r.say == r.state["next_question"] and any("\u0c00" <= c <= "\u0c7f" for c in r.say)
    # A plain Telugu answer switches the same way, read without the AI.
    plain = CallFlow(visit, "en", extract=scripted())
    r = plain.turn("మూడు తరగతులు చూశాను")
    assert r.lang == "te" and r.state["data"]["classrooms_observed"] == 3 and not r.ai


def test_naming_a_language_in_an_answer_does_not_switch(visit):
    flow = CallFlow(visit, "en", extract=scripted({"classrooms_observed": 3}))
    assert flow.turn("Three classrooms, all Kannada medium").lang == "en"


def test_ask_by_voice_switches_language_on_request():
    langs = []
    flow = AskFlow(lambda q, lang: langs.append(lang) or {"sentence": "x", "language": lang})
    r = flow.turn("can you talk in Telugu")
    assert (r.say, r.lang, langs) == (ask_call.line("switched", "te"), "te", [])
    assert flow.turn("How many schools need follow up?").lang == "te"   # asked in English, answered in Telugu
    flow.turn("ಎಷ್ಟು ಶಾಲೆಗಳು?")                                          # asked in Kannada: answered in Kannada
    assert langs == ["te", "kn"]
    assert flow.nudge(2).say == ask_call.line("nudge_2", "kn")


# ------------------------------------------------------------------ asking by voice

ANSWER = {"sentence": "12 schools to follow up in Block A.", "follow_up": {"total": 12, "rows": []}, "plan": {}}


def test_a_spoken_question_gets_the_typed_answer_read_aloud():
    asked = []
    flow = AskFlow(lambda q, lang: asked.append(q) or ANSWER)
    r = flow.turn("  which   block needs follow up ")
    assert asked == ["which block needs follow up"]
    assert r.say == "12 schools to follow up in Block A. The details are in the chat."
    assert r.message() == {"type": "answer", "heard": "which block needs follow up", "say": r.say, "answer": ANSWER,
                           "ok": True, "ended": False, "lang": "en"}
    assert AskFlow(lambda q, lang: {"sentence": "78%."}).turn("x").say == "78%."  # nothing more to see


@pytest.mark.parametrize("error, line", [(PermissionError("no"), "denied"), (ProviderError("openrouter", 503, "down"), "busy"),
                                         (ProviderNotConfigured("no key"), "busy"), (ValueError("bad plan"), "busy")])
def test_a_spoken_question_that_cannot_be_answered(error, line):
    def fail(q, lang):
        raise error
    r = AskFlow(fail).turn("how many schools")
    assert (r.say, r.ok, r.answer) == (ask_call.line(line, 'en'), False, None)


def test_silence_and_a_long_call_in_ask():
    flow = AskFlow(lambda q, lang: ANSWER, max_turns=1)
    assert flow.turn("").say == ask_call.line("again", "en") and flow.turns == 0
    assert [flow.nudge(n).ended for n in (1, 2, 3)] == [False, False, True]
    flow.turn("one")
    assert flow.turn("two").ended


def _ask_call(client, h, **over):
    return client.post(f"{API}/calls/ask", json={"programme": "step", "language": "hi", **over}, headers=h)


def test_ask_call_token_carries_the_question_mode(client, livekit_on):
    assert client.get(f"{API}/system/features").json()["ask_call"] == {"en": True, "hi": True, "kn": True, "te": True}
    h = login(client, "DEMO-CRP-G1")
    r = _ask_call(client, h)
    assert r.status_code == 201, r.text
    claims = jwt.decode(r.json()["token"], livekit_on.livekit_api_secret, algorithms=["HS256"])
    job = json.loads(claims["roomConfig"]["agents"][0]["metadata"])
    assert job == {"mode": "ask", "programme_code": "step", "language": "hi", "user_id": job["user_id"], "max_minutes": 10}
    assert claims["video"]["canPublishSources"] == ["microphone"]


def test_ask_call_checks_the_programme_and_the_set_up(client, livekit_on, monkeypatch):
    h = login(client, "DEMO-CRP-G1")
    assert _ask_call(client, h, programme="pbl").status_code == 403
    assert _ask_call(client, h, language="ta").status_code == 422
    monkeypatch.setattr(livekit_on, "openrouter_api_key", "")
    assert _ask_call(client, h).status_code == 503
    assert client.get(f"{API}/system/features").json()["ask_call"]["hi"] is False


def test_ask_call_works_for_all_programmes_like_typed_questions(client, livekit_on):
    """The corner panel starts on "All programmes" for anyone in more than one programme."""
    assert _ask_call(client, login(client, "DEMO-CRP-G1"), programme="all").status_code == 201  # step + shikshagraha
    assert _ask_call(client, login(client, "DEMO-T-BR"), programme="all").status_code == 403    # PBL only


def test_ask_call_is_off_without_livekit(client):
    h = login(client, "DEMO-CRP-G1")
    assert _ask_call(client, h).status_code == 503


# ------------------------------------------------------------------ POST /calls

@pytest.fixture
def livekit_on(monkeypatch):
    s = get_settings()
    for k, v in {"livekit_url": "ws://livekit:7880", "livekit_public_url": "ws://localhost:7880",
                 "livekit_api_key": "test-key", "livekit_api_secret": "test-secret-0123456789abcdef0123456789",
                 "openrouter_api_key": "x", "deepgram_api_key": "x", "elevenlabs_api_key": "x",
                 "elevenlabs_voice_id": "x", "sarvam_api_key": "x"}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr("app.routes.system.livekit_reachable", lambda s: True)
    return s


def _school(client, h):
    return client.get(f"{API}/schools", params={"programme": "step"}, headers=h).json()[0]["id"]


def _call(client, h, **over):
    body = {"template_code": "step_crp_visit", "programme_code": "step", "school_id": _school(client, h), "language": "kn"}
    return client.post(f"{API}/calls", json={**body, **over}, headers=h)


def test_live_call_is_off_without_livekit(client):
    h = login(client, "DEMO-CRP-G1")
    assert client.get(f"{API}/system/features").json()["call_live"] == {"en": False, "hi": False, "kn": False, "te": False}
    r = _call(client, h)
    assert r.status_code == 503
    assert "tap-to-answer" in r.json()["detail"]


def test_call_token_is_for_one_room_with_the_agent(client, livekit_on):
    assert client.get(f"{API}/system/features").json()["call_live"]["kn"] is True
    h = login(client, "DEMO-CRP-G1")
    school = _school(client, h)
    r = _call(client, h, school_id=school)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["url"] == "ws://localhost:7880"
    claims = jwt.decode(body["token"], livekit_on.livekit_api_secret, algorithms=["HS256"])
    grant = claims["video"]
    assert grant["roomJoin"] is True and grant["room"] == body["room"]
    assert grant["canPublishSources"] == ["microphone"]
    assert claims["exp"] - claims["nbf"] <= 5 * 60
    dispatch = claims["roomConfig"]["agents"][0]
    assert dispatch["agentName"] == "awaaz-call"
    job = json.loads(dispatch["metadata"])
    assert job == {"mode": "report", "template_code": "step_crp_visit", "programme_code": "step", "school_id": school,
                   "language": "kn", "user_id": job["user_id"], "max_minutes": 10}


def test_call_checks_the_school_and_the_report_type(client, livekit_on):
    h = login(client, "DEMO-CRP-G1")
    assert _call(client, h, school_id=999_999).status_code == 403
    assert _call(client, h, template_code="pbl_session_log", programme_code="pbl").status_code == 404
    assert _call(client, h, language="ta").status_code == 422


def test_starting_calls_is_rate_limited(client, livekit_on):
    h = login(client, "DEMO-CRP-G1")
    codes = [_call(client, h).status_code for _ in range(7)]
    assert codes[:6] == [201] * 6 and codes[6] == 429


def test_live_call_needs_streaming_speech(client, livekit_on, monkeypatch):
    monkeypatch.setattr(livekit_on, "stt_routing", "kn:openrouter,hi:deepgram,en:deepgram")
    # Sarvam still hears Kannada (it works out the language), so the call is offered...
    assert client.get(f"{API}/system/features").json()["call_live"]["kn"] is True
    # ...but without Sarvam, OpenRouter (whole recordings only) cannot carry a live call.
    monkeypatch.setattr(livekit_on, "sarvam_api_key", "")
    assert client.get(f"{API}/system/features").json()["call_live"]["kn"] is False


def test_free_text_is_summed_up_in_the_reports_language(visit):
    """A Hindi call read back its next steps in English ("Start a library for the children")."""
    from app.business_logic.extraction import build_messages, build_photo_messages

    def system(lang):
        return build_messages(visit, "...", lang)[0]["content"]
    assert "short summary written in Hindi (in Devanagari script)" in system("hi")
    assert "written in Kannada (in Kannada script)" in system("kn") and "written in Telugu (in Telugu script)" in system("te")
    assert "short summary written in English." in system("en") and "Keep English terms" not in system("en")
    assert "English summary" not in system("hi")
    photo = build_photo_messages(visit, "aGk=", "image/png", "te")[0]["content"]
    assert "written in Telugu (in Telugu script)" in photo


def test_each_question_says_how_long_an_answer_to_expect(visit):
    """Awaaz waits less after "how many?" and more after "tell me about your visit" (call_agent.PAUSES)."""
    flow = CallFlow(visit, "en", extract=scripted({"hm_discussion_done": True}, ValueError("bad json")))
    assert flow.opening().expects == "long"                                   # an open question
    r = flow.turn("three")                                                    # read without the AI
    assert r.state["next_field"] == "observation_score" and r.expects == "short"
    assert flow.nudge(1).expects == "short"                                   # a check-in repeats it
    assert flow.turn("4").expects == "short"                                  # yes/no next
    r = flow.turn("we discussed it")                                          # the AI fills hm_discussion_done
    assert r.state["next_field"] == "action_points" and r.expects == "long"   # free text next
    assert flow.turn("um the next steps are").expects == "long"               # unreadable: asked again, same wait
    done = {"next_field": None, "complete": True}
    assert live_call.expects(visit, done) == "normal"                         # the read-back: yes, or a correction
    assert live_call.expects(visit, {"next_field": "follow_up_date"}) == "normal"
