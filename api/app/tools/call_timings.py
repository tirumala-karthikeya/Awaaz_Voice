"""Where a live call's time goes, from the agent's logs.

    docker logs awaaz-agent-1 2>&1 | uv run python -m app.tools.call_timings
    docker logs --since 1h awaaz-agent-1 2>&1 | uv run python -m app.tools.call_timings

Reads the agent's "turn timing", "first sound" and "voice timing" lines (app.agent.call_agent)
and prints the median, 90th percentile and worst case for each step, plus provider switches.
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict

STEPS = [  # (log message, field, what it measures)
    ("first sound", "wait_ms", "You stop talking -> Awaaz makes a sound (what people wait through)"),
    ("turn timing", "eou_ms", "  You stop talking -> turn decided (silence wait + last words)"),
    ("turn timing", "eou_short_ms", "    ...after a question for a number, yes/no or option"),
    ("turn timing", "eou_normal_ms", "    ...after the read-back, a date, or in an ask call"),
    ("turn timing", "eou_long_ms", "    ...after the opening question or one for free text"),
    ("turn timing", "transcript_ms", "  You stop talking -> final words from speech-to-text"),
    ("turn timing", "think_ai_ms", "  Reading the turn with the LLM"),
    ("turn timing", "think_plain_ms", "  Reading the turn without it (short answers, yes to send)"),
    ("voice timing", "ttfb_ms", "  Text-to-speech: first audio of a line"),
]


def parse(lines) -> list[dict]:
    rows = []
    for line in lines:
        start = line.find("{")
        if start == -1:
            continue
        try:
            rows.append(json.loads(line[start:]))
        except ValueError:
            continue
    return rows


def pct(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p * (len(ordered) - 1)))]


def report(rows: list[dict]) -> str:
    values: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in rows:
        if row.get("message") == "turn timing" and "think_ms" in row:
            row = {**row, ("think_ai_ms" if row.get("ai", True) else "think_plain_ms"): row["think_ms"]}
            if row.get("pause") and isinstance(row.get("eou_ms"), (int, float)):
                row[f"eou_{row['pause']}_ms"] = row["eou_ms"]
        for msg, field, _ in STEPS:
            if row.get("message") == msg and isinstance(row.get(field), (int, float)):
                values[(msg, field)].append(row[field])
    acked = [r.get("acked") for r in rows if r.get("message") == "turn timing" and not r.get("typed")]
    out = [f"{'step':<70} {'n':>4} {'median':>7} {'p90':>7} {'worst':>7}"]
    for msg, field, label in STEPS:
        v = values.get((msg, field))
        if v:
            out.append(f"{label:<70} {len(v):>4} {statistics.median(v):>6.0f}ms {pct(v, .9):>5.0f}ms {max(v):>5.0f}ms")
        else:
            out.append(f"{label:<70} {0:>4}       -       -       -")
    if acked:
        out.append(f"\nSpoken turns that needed \"Okay.\" first (took over 0.6 s to read): {sum(map(bool, acked))} of {len(acked)}")
    providers = defaultdict(list)
    for row in rows:
        if row.get("message") == "voice timing" and isinstance(row.get("ttfb_ms"), (int, float)):
            providers[row.get("provider", "?")].append(row["ttfb_ms"])
    for name, v in sorted(providers.items()):
        out.append(f"Voice {name}: median first audio {statistics.median(v):.0f} ms over {len(v)} lines")
    switches = [r for r in rows if str(r.get("message", "")).endswith(("provider failed, using the next one", "provider back"))]
    for r in switches:
        out.append(f"{r.get('timestamp', '')}  {r['message']}: {r.get('provider')}")
    return "\n".join(out)


if __name__ == "__main__":
    print(report(parse(sys.stdin)))
