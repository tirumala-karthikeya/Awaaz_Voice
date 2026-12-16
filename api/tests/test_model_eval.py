from app.tools.model_eval import cer, field_accuracy, normalise, summarise, wer
from tests.test_flow_engine import TODAY, tpl


def test_error_rates():
    assert wer("three classes observed", "three classes observed") == 0
    assert wer("three classes observed", "tree classes observed") == 1 / 3
    assert cer("ಮೂರು ತರಗತಿಗಳು", "ಮೂರು ತರಗತಿಗಳು।") == 0  # punctuation ignored
    assert 0 < cer("ಮೂರು ತರಗತಿಗಳು", "ಮೂರು ತರಗತಿ") < 0.5
    assert normalise("Hello, World!") == "hello world"


def test_field_accuracy():
    t = tpl("pbl_brp_visit")
    acc, wrong = field_accuracy(t, {"grade": 7, "students_present": 34, "materials_missing": "chart paper"},
                                {"grade": "7", "students_present": 43, "materials_missing": "no charts"}, TODAY)
    assert wrong == ["students_present"] and round(acc, 2) == 0.67


def test_summary_table():
    md = summarise([{"language": "kn", "provider": "sarvam", "cer": 0.1, "wer": 0.3, "latency_ms": 900, "field_accuracy": 1.0}])
    assert "| kn | sarvam | 1 | 0 | 0.100 |" in md
