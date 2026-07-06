"""Aurion Boredom Proxy Bot v1.

A deterministic friction proxy for the local game UI and player-proof chain.
It does not prove fun. It flags boredom risks that are visible before a human
playtest: weak reward, missing next goal, report/proof hiding, debug dominance,
or raw API copy on player surfaces.
"""

from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.confused_player_bot_v1 import run_confused_player
from tools.one_more_click_bot_v1 import run_one_more_click

_SCHEMA = "boredom_proxy_bot_v1"
_LOW = "BOREDOM_RISK_LOW"
_MEDIUM = "BOREDOM_RISK_MEDIUM"
_HIGH = "BOREDOM_RISK_HIGH"

_STEP_POINTS: dict[str, int] = {
    "confused_player_can_continue": 12,
    "one_more_click_ready": 14,
    "reward_visible": 12,
    "next_goal_visible": 12,
    "report_path_visible": 10,
    "proof_path_visible": 10,
    "player_copy_not_raw": 10,
    "dev_dump_not_primary": 8,
    "progression_source_ready": 8,
    "human_handoff_ready": 4,
}


def classify_boredom(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    if int(score) >= 90 and not failed:
        return _LOW
    if int(score) < 70 or {"one_more_click_ready", "next_goal_visible"} & failed:
        return _HIGH
    return _MEDIUM


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {"name": str(name), "ok": bool(ok), "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0), "detail": str(detail), "suggested_fix": _suggested_fix(name), "evidence": dict(evidence or {})}


def _suggested_fix(name: str) -> str:
    fixes = {
        "confused_player_can_continue": "Fix first-screen clarity before adding more content.",
        "one_more_click_ready": "Ensure every major action produces a visible result and next action.",
        "reward_visible": "Keep reward panel and proof/reward strip visible after the first action.",
        "next_goal_visible": "Make nextStepPanel or next_hint visually dominant after actions.",
        "report_path_visible": "Surface Report Journal as a player reward trail.",
        "proof_path_visible": "Keep proof/replay links visible next to reports.",
        "player_copy_not_raw": "Keep raw command tokens out of player-facing summary/next_hint.",
        "dev_dump_not_primary": "Fold debug/dev controls away from the public player surface.",
        "progression_source_ready": "Repair 30-minute progression/one-more-click source proof first.",
        "human_handoff_ready": "Keep manual packet, triage, and backlog scripts ready.",
    }
    return fixes.get(str(name), "Reduce this friction before judging human fun.")


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for step in steps:
        if bool(step.get("ok")):
            continue
        name = str(step.get("name") or "unknown")
        severity = "P0" if name in {"confused_player_can_continue", "one_more_click_ready", "next_goal_visible"} else "P1"
        out.append({"severity": severity, "surface": "boredom_proxy", "summary": f"Boredom/friction risk: {name}", "evidence": str(step.get("detail") or ""), "suggested_fix": _suggested_fix(name)})
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "boredom_proxy_bot_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    lines = ["# Aurion Boredom Proxy Bot v1", "", f"Verdict: `{doc.get('verdict')}`", f"Friction score: `{doc.get('engagement_friction_score')}` / 100", "", "## Steps", ""]
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            mark = "PASS" if step.get("ok") else "FAIL"
            lines.append(f"- `{mark}` **{step.get('name')}** — {step.get('detail')} (+{int(step.get('points') or 0)})")
    lines.extend(["", "## Friction points", ""])
    frictions = doc.get("friction_points") if isinstance(doc.get("friction_points"), list) else []
    if not frictions:
        lines.append("- none")
    for item in frictions:
        if isinstance(item, dict):
            lines.append(f"- `{item.get('severity')}` {item.get('summary')} — {item.get('suggested_fix')}")
    (report_dir / "boredom_proxy_bot_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    rows = []
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            cls = "ok" if step.get("ok") else "bad"
            rows.append("<tr>" + f"<td class='{cls}'>{html.escape('PASS' if step.get('ok') else 'FAIL')}</td>" + f"<td>{html.escape(str(step.get('name') or ''))}</td>" + f"<td>{html.escape(str(step.get('detail') or ''))}</td>" + f"<td>{int(step.get('points') or 0)}</td>" + "</tr>")
    html_doc = f"""<!doctype html><html><head><meta charset='utf-8'><title>Aurion Boredom Proxy Bot</title><style>body{{font-family:system-ui;background:#17120f;color:#fff5eb;margin:32px}}.ok{{color:#a7f3d0}}.bad{{color:#fda4af}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}}</style></head><body><h1>Aurion Boredom Proxy Bot v1</h1><p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p><p><b>Score:</b> <code>{int(doc.get('engagement_friction_score') or 0)}/100</code></p><table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table></body></html>"""
    (report_dir / "boredom_proxy_bot_v1.html").write_text(html_doc, encoding="utf-8")


def run_boredom_proxy(*, workdir: Path, report_dir: Path) -> dict[str, Any]:
    out_dir = guard_repo_write(Path(report_dir).resolve())
    work = guard_repo_write(Path(workdir).resolve())
    confused = run_confused_player(report_dir=out_dir / "confused_source")
    one_more = run_one_more_click(workdir=work / "one_more_click_work", report_dir=out_dir / "one_more_click_source")
    one_steps = {str(s.get("name")): s for s in one_more.get("steps", []) if isinstance(s, dict)}
    confused_steps = {str(s.get("name")): s for s in confused.get("steps", []) if isinstance(s, dict)}
    guardrails = "\n".join(str(x) for x in one_more.get("guardrails", []))
    steps = [
        _step("confused_player_can_continue", confused.get("verdict") == "CONFUSED_PLAYER_CAN_CONTINUE", f"confused verdict={confused.get('verdict')}"),
        _step("one_more_click_ready", one_more.get("verdict") == "ONE_MORE_CLICK_READY", f"one-more-click verdict={one_more.get('verdict')}"),
        _step("reward_visible", bool(one_steps.get("ui_reward_surface_visible", {}).get("ok")) and bool(confused_steps.get("reward_surface_visible", {}).get("ok")), "Reward surface is visible in UI and one-more-click proof."),
        _step("next_goal_visible", bool(one_steps.get("ui_next_step_surface_visible", {}).get("ok")) and bool(confused_steps.get("next_goal_surface_visible", {}).get("ok")), "Next goal surface is visible."),
        _step("report_path_visible", bool(confused_steps.get("report_proof_path_visible", {}).get("ok")), "Report path is present in player UI."),
        _step("proof_path_visible", bool(one_steps.get("report_proof_path_visible", {}).get("ok")), "Proof/replay path is present after action."),
        _step("player_copy_not_raw", not one_more.get("failed_steps"), "One-more-click source has no raw-copy failed steps."),
        _step("dev_dump_not_primary", bool(confused_steps.get("developer_tools_not_primary", {}).get("ok")), "Developer controls are not dominant."),
        _step("progression_source_ready", one_more.get("source_progression_verdict") == "PROGRESSION_30MIN_PLAYABLE", f"source progression={one_more.get('source_progression_verdict')}"),
        _step("human_handoff_ready", "cannot prove fun" in guardrails.lower() and (ROOT / "tools" / "human_playtest_backlog_v1.py").is_file(), "Automation hands off to human playtest instead of claiming fun."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step["name"]) for step in steps if not bool(step.get("ok"))]
    verdict = classify_boredom(score, failed)
    frictions = _friction_points(steps)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _LOW,
        "verdict": verdict,
        "engagement_friction_score": score,
        "max_score": 100,
        "failed_steps": failed,
        "friction_points": frictions,
        "steps": steps,
        "source_verdicts": {"confused_player": confused.get("verdict"), "one_more_click": one_more.get("verdict"), "progression_30min": one_more.get("source_progression_verdict")},
        "guardrails": ["Boredom proxy cannot prove fun.", "It only measures obvious friction before human playtest.", "Human playtest packet remains required."],
        "determinism": {"network": "local in-process progression HTTP only", "random": False, "wall_clock_used_for_truth": False, "direct_core_state_mutation": False},
    }
    _write_reports(doc, out_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion Boredom Proxy Bot v1")
    parser.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "boredom_proxy_bot_v1"))
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "boredom_proxy_bot"))
    args = parser.parse_args(argv)
    try:
        doc = run_boredom_proxy(workdir=Path(str(args.workdir)), report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({"schema": "boredom_proxy_bot_result_v1", "ok": doc["ok"], "verdict": doc["verdict"], "engagement_friction_score": doc["engagement_friction_score"], "failed_steps": doc["failed_steps"]}))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        print(f"[BOREDOM_PROXY_BOT] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
