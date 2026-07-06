"""Aurion First Day Guide Gate v1.

Static deterministic gate for the v36 human-proxy first-day guide. It verifies
that the guide is UI-only, loaded after the scene polish stack, and gives every
player scene a small action -> reward -> report -> next-click path without
claiming human fun.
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

_SCHEMA = "first_day_guide_gate_v1"
_PASS = "FIRST_DAY_GUIDE_READY"
_NEEDS = "FIRST_DAY_GUIDE_NEEDS_P1_POLISH"
_BLOCKED = "FIRST_DAY_GUIDE_BLOCKED"

INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
GUIDE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_first_day_guide_v36.js"
POLISH = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_polish_v31.js"

_STEP_POINTS: dict[str, int] = {
    "guide_file_exists": 8,
    "guide_loaded_after_scene_polish": 10,
    "five_scene_guide_model": 10,
    "ui_only_no_network_or_command": 12,
    "action_reward_report_next_loop": 14,
    "human_proxy_disclaimer": 6,
    "scene_switch_uses_existing_owners": 10,
    "started_and_collapsed_state_safe": 8,
    "observer_and_bounded_refresh": 8,
    "public_api_object_present": 8,
    "player_pain_copy_present": 6,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required first-day guide file missing: {path}")
    return path.read_text(encoding="utf-8")


def _suggested_fix(name: str) -> str:
    fixes = {
        "guide_file_exists": "Keep clients/game_api/web_ui/ui/modules/ui_first_day_guide_v36.js in the public UI bundle.",
        "guide_loaded_after_scene_polish": "Load ui_first_day_guide_v36.js after ui_scene_polish_v31.js in index.html.",
        "five_scene_guide_model": "Keep Village, Map, Quests, Reports and More as the first-day guide scenes.",
        "ui_only_no_network_or_command": "The guide must remain DOM-only and must not call backend, command endpoints, fetch, XHR or sendBeacon.",
        "action_reward_report_next_loop": "Every scene must include action, reward, report/proof and next-click copy.",
        "human_proxy_disclaimer": "State in gate/docs that this is a deterministic human-proxy heuristic, not a real human fun verdict.",
        "scene_switch_uses_existing_owners": "Guide buttons must switch scenes through AurionSceneDirector/AurionStageShell or existing tabs.",
        "started_and_collapsed_state_safe": "Guide may read local/session storage for presentation but must not write game state.",
        "observer_and_bounded_refresh": "Use MutationObserver and bounded refresh because legacy UI renders asynchronously.",
        "public_api_object_present": "Expose window.AurionFirstDayGuide for runtime browser verification.",
        "player_pain_copy_present": "Copy must answer what to click, why it matters, reward to look for, and where to go next.",
    }
    return fixes.get(str(name), "Repair the named first-day guide contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_first_day_guide(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "guide_file_exists",
        "guide_loaded_after_scene_polish",
        "five_scene_guide_model",
        "ui_only_no_network_or_command",
        "action_reward_report_next_loop",
    }
    if int(score) >= 95 and not failed:
        return _PASS
    if failed & blockers or int(score) < 75:
        return _BLOCKED
    return _NEEDS


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for step in steps:
        if bool(step.get("ok")):
            continue
        name = str(step.get("name") or "unknown")
        severity = "P0" if classify_first_day_guide(0, [name]) == _BLOCKED else "P1"
        out.append({
            "severity": severity,
            "surface": "first_day_guide",
            "summary": f"First-day guide issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    safe = guard_repo_write(Path(report_dir).resolve())
    safe.mkdir(parents=True, exist_ok=True)
    (safe / "first_day_guide_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    lines = [
        "# Aurion First Day Guide Gate v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('first_day_guide_score')}` / 100",
        "",
        "This is a deterministic human-proxy UX heuristic, not a real human fun verdict.",
        "",
        "## Steps",
        "",
    ]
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
    (safe / "first_day_guide_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows: list[str] = []
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            cls = "ok" if step.get("ok") else "bad"
            rows.append(
                "<tr>"
                + f"<td class='{cls}'>{html.escape('PASS' if step.get('ok') else 'FAIL')}</td>"
                + f"<td>{html.escape(str(step.get('name') or ''))}</td>"
                + f"<td>{html.escape(str(step.get('detail') or ''))}</td>"
                + f"<td>{int(step.get('points') or 0)}</td>"
                + "</tr>"
            )
    html_doc = (
        "<!doctype html><html><head><meta charset='utf-8'><title>Aurion First Day Guide Gate</title>"
        "<style>body{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}.ok{color:#86efac}.bad{color:#fca5a5}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}</style>"
        "</head><body><h1>Aurion First Day Guide Gate v1</h1>"
        f"<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p>"
        f"<p><b>Score:</b> <code>{int(doc.get('first_day_guide_score') or 0)}/100</code></p>"
        "<p>This is a deterministic human-proxy UX heuristic, not a real human fun verdict.</p>"
        f"<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "</body></html>"
    )
    (safe / "first_day_guide_gate_v1.html").write_text(html_doc, encoding="utf-8")


def run_first_day_guide_gate(*, report_dir: Path) -> dict[str, Any]:
    index = _read(INDEX)
    _read(POLISH)
    guide = _read(GUIDE)

    guide_pos = index.find("ui/modules/ui_first_day_guide_v36.js")
    polish_pos = index.find("ui/modules/ui_scene_polish_v31.js")
    scene_tokens = ("village", "map", "quests", "reports", "more")
    no_network_tokens = ("fetch(", "XMLHttpRequest", "sendBeacon", "navigator.sendBeacon", "/api/game/command", "/api/game/session/start", "POST")
    no_network = all(token not in guide for token in no_network_tokens)
    loop_tokens = ("action", "reward", "report", "proof", "replay", "next click", "What to click", "why", "Reward to look for")
    pain_tokens = ("choice overload", "when unsure", "not a wall of systems", "what to click", "why it matters", "where to go next")

    gate_source = Path(__file__).read_text(encoding="utf-8")

    steps = [
        _step("guide_file_exists", GUIDE.is_file(), "First-day guide JS file exists."),
        _step("guide_loaded_after_scene_polish", polish_pos >= 0 and guide_pos > polish_pos, "index.html loads the guide after scene polish."),
        _step("five_scene_guide_model", "FLOW" in guide and all(token in guide for token in scene_tokens), "Guide defines Village/Map/Quests/Reports/More."),
        _step("ui_only_no_network_or_command", no_network, "Guide contains no backend calls or command endpoints."),
        _step("action_reward_report_next_loop", all(token in guide for token in loop_tokens), "Guide copy contains action/reward/report/proof/replay/next-click loop."),
        _step("human_proxy_disclaimer", "human-proxy" in gate_source and "not a real human fun verdict" in gate_source, "Gate labels the guide as deterministic human-proxy only."),
        _step("scene_switch_uses_existing_owners", "AurionSceneDirector.setScene" in guide and "AurionStageShell.setPane" in guide and "tab_village" in guide, "Guide switches through existing scene owners or tabs."),
        _step("started_and_collapsed_state_safe", "hasPlayer" in guide and "sessionStorage" in guide and "localStorage" in guide and "STORAGE_KEY" in guide, "Guide only uses browser storage for presentation state."),
        _step("observer_and_bounded_refresh", "MutationObserver" in guide and "setInterval" in guide and "1500" in guide, "Guide re-applies after late DOM rendering."),
        _step("public_api_object_present", "window.AurionFirstDayGuide" in guide and "version: VERSION" in guide, "Browser can verify the guide object."),
        _step("player_pain_copy_present", all(token.lower() in guide.lower() for token in pain_tokens), "Guide copy addresses what to click, why it matters, reward and next destination."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step.get("name")) for step in steps if not bool(step.get("ok"))]
    verdict = classify_first_day_guide(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "first_day_guide_score": score,
        "failed_steps": failed,
        "steps": steps,
        "friction_points": _friction_points(steps),
        "surfaces": ["village", "map", "quests", "reports", "more"],
        "guardrails": [
            "This is not a real human fun verdict.",
            "The guide is UI-only and does not mutate Core or game truth-state.",
            "The next human playtest still has authority over perceived fun and clarity.",
        ],
        "side_effects": ["DOM presentation only", "reports/first_day_guide/*"],
    }
    _write_reports(doc, report_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion First Day Guide Gate v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "first_day_guide"))
    args = parser.parse_args(argv)
    try:
        doc = run_first_day_guide_gate(report_dir=Path(str(args.report_dir)))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[FIRST_DAY_GUIDE_GATE] ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"{doc['verdict']}, score {doc['first_day_guide_score']}/100")
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
