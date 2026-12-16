"""Week-1 accuracy test: which speech-to-text works for Kannada / Telugu / Hindi / English,
and does the AI pull the right fields out of the transcript?

    uv run python -m app.tools.model_eval --manifest eval/manifest.csv \\
        --providers deepgram,sarvam,openrouter:openai/gpt-4o-transcribe --out eval/results

manifest.csv columns (see eval/manifest.example.csv):
  audio      path to the clip, relative to the manifest (webm, m4a, mp3, wav...)
  language   kn | te | hi | en
  reference  what was actually said, typed by a person (the "answer key")
  template   optional - template code, e.g. step_crp_visit
  expected   optional - JSON of the field values a person expects, e.g. {"classrooms_observed": 3}

For each clip and provider it records
  WER  word error rate      (lower is better; Indian-language WER looks high because of spelling variants)
  CER  character error rate (fairer for Kannada / Hindi; use this to compare providers)
  latency, and - if `expected` is given - field accuracy of the AI extraction.
It also extracts from the human reference transcript ("reference" row), so you can
tell speech-recognition mistakes apart from AI-extraction mistakes.

Use consenting adult volunteers and scripted / mock reports only: no real
children's names or real school data in test clips.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

from app.business_logic import extraction, flow_engine
from app.services import audio as audio_svc
from app.services import speech


# ---------------------------------------------------------------- metrics
def normalise(text: str) -> str:
    out = []
    for ch in unicodedata.normalize("NFC", text.lower()):
        cat = unicodedata.category(ch)
        if cat.startswith("P") or cat.startswith("S"):
            out.append(" ")
        else:
            out.append(ch)
    return " ".join("".join(out).split())


def _edit_distance(a: list, b: list) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def wer(reference: str, hypothesis: str) -> float:
    ref, hyp = normalise(reference).split(), normalise(hypothesis).split()
    return _edit_distance(ref, hyp) / max(1, len(ref))


def cer(reference: str, hypothesis: str) -> float:
    ref, hyp = list(normalise(reference).replace(" ", "")), list(normalise(hypothesis).replace(" ", ""))
    return _edit_distance(ref, hyp) / max(1, len(ref))


def field_accuracy(template: dict, expected: dict, got: dict, today: date) -> tuple[float, list[str]]:
    """Share of expected fields the AI got right. Free-text fields only need to be filled."""
    fields = {f["key"]: f for f in template["fields"]}
    wrong = []
    for key, want in expected.items():
        f = fields.get(key)
        if f is None:
            continue
        try:
            w, g = flow_engine.coerce(f, want, today), flow_engine.coerce(f, got.get(key), today)
        except flow_engine.CoercionError:
            wrong.append(key)
            continue
        ok = (g is not None) if f["type"] == "text" else (sorted(map(str, w)) == sorted(map(str, g or [])) if f["type"] == "multi_choice" else w == g)
        if not ok:
            wrong.append(key)
    n = len([k for k in expected if k in fields])
    return (1 - len(wrong) / n if n else 1.0), wrong


# ---------------------------------------------------------------- runner
def load_templates() -> dict[str, dict]:
    import yaml

    from app.scripts.load_config import SEED_DIR

    out = {}
    for p in (SEED_DIR / "templates").glob("*.yaml"):
        t = yaml.safe_load(p.read_text(encoding="utf-8"))
        out[t["code"]] = t
    return out


def run(manifest: Path, providers: list[str], out_dir: Path, extract: bool = True) -> Path:
    templates = load_templates()
    rows = list(csv.DictReader(open(manifest, encoding="utf-8")))
    out_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    results = []

    for i, row in enumerate(rows, 1):
        clip = (manifest.parent / row["audio"]).resolve()
        lang = row["language"].strip()
        tpl = templates.get((row.get("template") or "").strip())
        expected = json.loads(row["expected"]) if (row.get("expected") or "").strip() else None
        print(f"[{i}/{len(rows)}] {row['audio']} ({lang})")
        try:
            wav = audio_svc.to_wav_16k_mono(clip.read_bytes())
            seconds = round(audio_svc.duration_seconds(wav), 1)
        except Exception as e:  # noqa: BLE001 - report and carry on
            results.append({"audio": row["audio"], "language": lang, "provider": "-", "error": f"audio: {e}"})
            continue

        candidates = [("reference", row["reference"], 0)] if (extract and tpl and expected) else []
        for spec in providers:
            name, _, model = spec.partition(":")
            started = time.perf_counter()
            try:
                text = speech.transcribe(wav, lang, provider=name, model=model or None)
                candidates.append((spec, text, int((time.perf_counter() - started) * 1000)))
            except Exception as e:  # noqa: BLE001
                results.append({"audio": row["audio"], "language": lang, "provider": spec, "seconds": seconds, "error": str(e)[:200]})

        for spec, text, latency in candidates:
            r = {"audio": row["audio"], "language": lang, "provider": spec, "seconds": seconds, "latency_ms": latency,
                 "wer": round(wer(row["reference"], text), 3), "cer": round(cer(row["reference"], text), 3),
                 "transcript": text, "error": ""}
            if extract and tpl and expected:
                try:
                    got = extraction.extract(tpl, text, lang, today=today)
                    acc, wrong = field_accuracy(tpl, expected, got, today)
                    r.update({"field_accuracy": round(acc, 3), "wrong_fields": ";".join(wrong), "extracted": json.dumps(got, ensure_ascii=False)})
                except Exception as e:  # noqa: BLE001
                    r["error"] = f"extraction: {str(e)[:150]}"
            results.append(r)

    cols = ["audio", "language", "provider", "seconds", "latency_ms", "wer", "cer", "field_accuracy", "wrong_fields", "transcript", "extracted", "error"]
    with open(out_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)
    summary = summarise(results)
    (out_dir / "summary.md").write_text(summary, encoding="utf-8")
    print("\n" + summary)
    return out_dir / "summary.md"


def summarise(results: list[dict]) -> str:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in results:
        groups[(r["language"], r["provider"])].append(r)
    lines = ["# Speech + extraction accuracy", "",
             "CER = character error rate (lower is better; compare providers on this for Kannada/Hindi).",
             "Field accuracy = share of expected fields the AI filled correctly. 'reference' = AI on the human transcript.", "",
             "| Language | Provider | Clips | Errors | Median CER | Median WER | Median latency (ms) | Field accuracy |",
             "|---|---|---|---|---|---|---|---|"]
    med = lambda xs: f"{statistics.median(xs):.3f}" if xs else "-"  # noqa: E731
    for (lang, prov), rs in sorted(groups.items()):
        ok = [r for r in rs if not r.get("error") and "cer" in r]
        lat = [r["latency_ms"] for r in ok if r.get("latency_ms")]
        fa = [r["field_accuracy"] for r in ok if "field_accuracy" in r]
        lines.append(f"| {lang} | {prov} | {len(rs)} | {len(rs) - len(ok)} | {med([r['cer'] for r in ok])} | "
                     f"{med([r['wer'] for r in ok])} | {int(statistics.median(lat)) if lat else '-'} | "
                     f"{f'{statistics.mean(fa):.0%}' if fa else '-'} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--providers", default="deepgram,sarvam,openrouter",
                    help="comma list; openrouter can name a model, e.g. openrouter:openai/whisper-1")
    ap.add_argument("--out", default="eval/results", type=Path)
    ap.add_argument("--no-extract", action="store_true", help="only measure speech-to-text")
    a = ap.parse_args()
    run(a.manifest, [p.strip() for p in a.providers.split(",") if p.strip()], a.out, extract=not a.no_extract)


if __name__ == "__main__":
    main()
