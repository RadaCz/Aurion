"""Aurion Manual Playtest Packet v1.

Purpose
-------
Generate a deterministic human-truth packet for the next manual /game pass.
Autoplayers prove reachability; this packet captures human clarity: what the
player sees, clicks, understands, enjoys, and where they lose motivation.

The tool is ops/support-only. It does not start a server, does not touch game
state, does not use network, and writes only review artifacts.
"""

from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.human_playtest_triage_v1 import build_answers_template

_SCHEMA = "manual_playtest_packet_v1"
_VERDICT = "MANUAL_PLAYTEST_PACKET_READY"

QUESTIONS: tuple[dict[str, str], ...] = (
    {"id": "first_thing_seen", "severity_hint": "P1", "prompt": "First thing I saw within 5 seconds:"},
    {"id": "first_click", "severity_hint": "P1", "prompt": "First thing I clicked:"},
    {"id": "understood_after_click", "severity_hint": "P0", "prompt": "After the click, did I understand what happened?"},
    {"id": "next_goal_visible", "severity_hint": "P0", "prompt": "Was the next goal visible without reading developer/debug text?"},
    {"id": "reward_signal", "severity_hint": "P1", "prompt": "Did I feel a small reward or progress signal?"},
    {"id": "confusing_moment", "severity_hint": "P1", "prompt": "What confused me first?"},
    {"id": "lost_motivation", "severity_hint": "P0", "prompt": "Where did I lose motivation or stop wanting to click?"},
    {"id": "wanted_next", "severity_hint": "P2", "prompt": "What did I want to see or do next?"},
    {"id": "report_replay_found", "severity_hint": "P1", "prompt": "Could I find the report/replay/proof after an action?"},
    {"id": "social_rank_visible", "severity_hint": "P1", "prompt": "Did I see my rank or a rival/social strip within the first minute?"},
    {"id": "act_badge_clear", "severity_hint": "P1", "prompt": "Did the Act I/II badge help me understand where I am in the session arc?"},
    {"id": "day2_return_signal", "severity_hint": "P0", "prompt": "Before logout, was a day-2 or daily-return hook visible?"},
    {"id": "one_sentence_verdict", "severity_hint": "P1", "prompt": "One sentence: does this feel like a game yet?"},
)


def _markdown(packet: dict[str, Any]) -> str:
    lines = [
        "# Aurion Manual Playtest Packet v1",
        "",
        f"Verdict: `{packet['verdict']}`",
        "",
        "## Run path",
        "",
        "1. Start the local server as usual.",
        "2. Open `/game/` in a clean or anonymous browser window.",
        "3. Play 10–30 minutes as a player, not as a programmer.",
        "4. Fill this file before reading logs or code.",
        "",
        "## Core questions",
        "",
    ]
    for q in packet["questions"]:
        lines.append(f"### {q['id']} [{q['severity_hint']}]")
        lines.append(q["prompt"])
        lines.append("")
        lines.append("Answer:")
        lines.append("")
    lines.extend([
        "## P0/P1/P2 triage rule",
        "",
        "- P0: blocks start/build/report/proof or makes the next step invisible.",
        "- P1: confusing, weak feedback, unclear reward, hard-to-find report/replay.",
        "- P2: polish, wording, visual hierarchy, nice-to-have clarity.",
        "",
        "## Final triage",
        "",
        "- P0:",
        "- P1:",
        "- P2:",
    ])
    return "\n".join(lines) + "\n"


def _html(packet: dict[str, Any]) -> str:
    rows = "".join(
        "<tr>"
        f"<td><code>{html.escape(q['id'])}</code></td>"
        f"<td>{html.escape(q['severity_hint'])}</td>"
        f"<td>{html.escape(q['prompt'])}</td>"
        "<td style='min-width:280px'> </td>"
        "</tr>"
        for q in packet["questions"]
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" /><title>Aurion Manual Playtest Packet</title>
<style>body{{font-family:system-ui;margin:32px;background:#0b1020;color:#e5e7eb}}.card{{border:1px solid #334155;border-radius:16px;padding:18px;background:#111827;margin-bottom:18px}}table{{border-collapse:collapse;width:100%}}th,td{{border-bottom:1px solid #334155;padding:10px;text-align:left;vertical-align:top}}th{{color:#93c5fd}}code{{color:#fef3c7}}</style></head>
<body>
<h1>Aurion Manual Playtest Packet</h1>
<div class="card"><p><b>Verdict:</b> <code>{html.escape(packet['verdict'])}</code></p><p>Autoplayers prove reachability. This packet captures human clarity and motivation.</p></div>
<div class="card"><h2>Run path</h2><ol><li>Start the local server.</li><li>Open <code>/game/</code> in a clean or anonymous browser window.</li><li>Play 10–30 minutes as a player.</li><li>Fill answers before reading logs or code.</li></ol></div>
<div class="card"><table><thead><tr><th>ID</th><th>Severity hint</th><th>Question</th><th>Answer</th></tr></thead><tbody>{rows}</tbody></table></div>
</body></html>
"""


def build_packet() -> dict[str, Any]:
    return {
        "schema": _SCHEMA,
        "ok": True,
        "verdict": _VERDICT,
        "purpose": "human clarity check after automated first-session/progression proof",
        "questions": list(QUESTIONS),
        "triage_rule": {
            "P0": "blocks start/build/report/proof or makes the next step invisible",
            "P1": "confusing, weak feedback, unclear reward, hard-to-find report/replay",
            "P2": "polish, wording, visual hierarchy, nice-to-have clarity",
        },
        "answers_template": "manual_playtest_answers_template.json",
        "triage_tool": "python -m tools.human_playtest_triage_v1 --answers reports/manual_playtest_packet/manual_playtest_answers_template.json",
        "determinism": {
            "wall_clock_used_for_truth": False,
            "network": "none",
            "direct_core_state_mutation": False,
        },
    }


def write_packet(*, report_dir: Path) -> dict[str, Any]:
    out = guard_repo_write(Path(report_dir).resolve())
    out.mkdir(parents=True, exist_ok=True)
    packet = build_packet()
    answers_template = build_answers_template(build_version="v619")
    (out / "manual_playtest_packet.json").write_text(canonical_dumps(packet) + "\n", encoding="utf-8")
    (out / "manual_playtest_answers_template.json").write_text(canonical_dumps(answers_template) + "\n", encoding="utf-8")
    (out / "manual_playtest_notes.md").write_text(_markdown(packet), encoding="utf-8")
    (out / "manual_playtest_notes.html").write_text(_html(packet), encoding="utf-8")
    return packet


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Aurion Manual Playtest Packet v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "manual_playtest_packet"))
    args = parser.parse_args(argv)
    try:
        packet = write_packet(report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({"schema": "manual_playtest_packet_result_v1", "ok": True, "verdict": packet["verdict"]}))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"[MANUAL_PLAYTEST_PACKET] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
