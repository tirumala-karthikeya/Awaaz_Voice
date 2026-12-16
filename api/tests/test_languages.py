"""Field languages: Hindi, Kannada and Telugu (English is the interface language)."""
from pathlib import Path

import yaml

from app.business_logic import flow_engine, live_call
from app.core.config import Settings
from tests.conftest import login

API = "/api/v1"
TEMPLATES = Path(__file__).parents[1] / "app" / "seed" / "templates"
FIELD_LANGS = {"hi", "kn", "te"}


def _texts(node, path=""):
    """Every translatable text in a template: dicts keyed by language."""
    if isinstance(node, dict):
        if "en" in node and set(node) <= set(flow_engine.LANGS):
            yield path, node
            return
        for k, v in node.items():
            yield from _texts(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _texts(v, f"{path}[{v.get('key', i) if isinstance(v, dict) else i}]")


def test_every_template_text_is_in_all_field_languages():
    gaps = [f"{f.name}{p}: {sorted(FIELD_LANGS - set(t))}"
            for f in sorted(TEMPLATES.glob("*.yaml"))
            for p, t in _texts(yaml.safe_load(f.read_text()))
            if FIELD_LANGS - set(t)]
    assert gaps == []


def test_fixed_phrases_cover_every_language():
    for table in (flow_engine._PHRASES, live_call.LINES):
        for key, texts in table.items():
            assert set(texts) == set(flow_engine.LANGS), key


def test_telugu_goes_to_sarvam_even_with_an_older_env():
    s = Settings(_env_file=None, stt_routing="kn:sarvam,hi:deepgram,en:deepgram", tts_routing="hi:elevenlabs")
    assert s.stt_routes["te"] == "sarvam" and s.tts_routes["te"] == "sarvam"
    assert s.stt_routes["hi"] == "deepgram"


def test_telugu_crp_gets_questions_and_choices_in_telugu(client):
    h = login(client, "DEMO-CRP-G2")
    me = client.get(f"{API}/auth/me", headers=h).json()
    assert me["language"] == "te"
    tpl = client.get(f"{API}/templates/step_crp_visit", headers=h).json()
    fields = {f["key"]: f for f in tpl["fields"]}
    assert fields["visit_date"]["label_text"] == "సందర్శన తేదీ"
    assert fields["support_needed"]["option_texts"]["teacher_training"] == "ఉపాధ్యాయ శిక్షణ"
    assert tpl["opening"].startswith("మీ పాఠశాల సందర్శన")


def test_telugu_read_back(client):
    h = login(client, "DEMO-CRP-G2")
    data = {"classrooms_observed": 2, "observation_score": 3, "hm_discussion_done": True, "action_points": "Reading time"}
    r = client.post(f"{API}/flow/step_crp_visit/turn", json={"data": data, "language": "te"}, headers=h).json()
    assert r["complete"] is True
    assert r["readback"].startswith("నేను నమోదు చేసింది ఇది:")
    assert "అవును" in r["readback"] and r["readback"].endswith("దీన్ని సమీక్షకు పంపమంటారా?")
