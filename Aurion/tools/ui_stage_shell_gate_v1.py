"""Aurion UI Stage Shell Gate v1.

Static, deterministic player-stage proof for the /game/ presentation shell.
It verifies that the v26 stage shell is loaded, UI-only, and turns the
accumulated dashboard into five readable player panes without mutating Core,
service.py, tick_runner.py, or game truth-state.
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

_SCHEMA = "ui_stage_shell_gate_v1"
_PASS = "PLAYER_STAGE_SHELL_READY"
_NEEDS = "PLAYER_STAGE_SHELL_NEEDS_P1_POLISH"
_BLOCKED = "PLAYER_STAGE_SHELL_BLOCKED"

INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
STAGE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_stage_shell_v26.js"

_STEP_POINTS: dict[str, int] = {
    "stage_shell_file_exists": 8,
    "stage_shell_script_loaded": 8,
    "loaded_after_existing_ui_modules": 6,
    "five_primary_panes_defined": 10,
    "tabs_bound_to_panes": 8,
    "stage_header_injected": 8,
    "one_scene_css_contract": 12,
    "debug_surfaces_hidden": 10,
    "start_card_hides_after_session": 8,
    "more_keeps_advanced_systems": 7,
    "ui_only_no_network_or_mutation": 10,
    "player_copy_guidance_present": 5,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required UI file missing: {path}")
    return path.read_text(encoding="utf-8")


def _suggested_fix(name: str) -> str:
    fixes = {
        "stage_shell_file_exists": "Keep clients/game_api/web_ui/ui/modules/ui_stage_shell_v26.js in the web UI bundle.",
        "stage_shell_script_loaded": "Load ui/modules/ui_stage_shell_v26.js from clients/game_api/web_ui/index.html.",
        "loaded_after_existing_ui_modules": "Load the stage shell after existing core UI modules so it can present already-created surfaces.",
        "five_primary_panes_defined": "Keep Village, Map, Quests, Reports, and More as the five primary panes.",
        "tabs_bound_to_panes": "Bind existing tab ids to the stage shell instead of creating a competing nav system.",
        "stage_header_injected": "Keep the player-facing stage header with title, hint, and mini-goal.",
        "one_scene_css_contract": "CSS must hide non-active major panes and display only the selected pane.",
        "debug_surfaces_hidden": "Hide Doctor/status/action/dev surfaces in normal player mode.",
        "start_card_hides_after_session": "Hide the first-start hero after a player/session exists so onboarding does not become a dead block.",
        "more_keeps_advanced_systems": "Keep Hero/Market/Alliance/advanced surfaces accessible through More, not deleted.",
        "ui_only_no_network_or_mutation": "The shell must stay presentation-only: no fetch, POST, sendBeacon, XHR, command endpoints, or state file writes.",
        "player_copy_guidance_present": "Each pane should have short player-facing hint copy, not raw API/debug wording.",
    }
    return fixes.get(str(name), "Repair the named player-stage shell contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_stage_shell(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "stage_shell_file_exists",
        "stage_shell_script_loaded",
        "five_primary_panes_defined",
        "one_scene_css_contract",
        "ui_only_no_network_or_mutation",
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
        severity = "P0" if classify_stage_shell(0, [name]) == _BLOCKED else "P1"
        out.append({
            "severity": severity,
            "surface": "player_stage_shell",
            "summary": f"Player stage shell issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "ui_stage_shell_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    lines = [
        "# Aurion UI Stage Shell Gate v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('stage_shell_score')}` / 100",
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
    (report_dir / "ui_stage_shell_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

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
        "<!doctype html><html><head><meta charset='utf-8'><title>Aurion UI Stage Shell Gate</title>"
        "<style>body{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}.ok{color:#86efac}.bad{color:#fca5a5}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}</style>"
        "</head><body><h1>Aurion UI Stage Shell Gate v1</h1>"
        f"<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p>"
        f"<p><b>Score:</b> <code>{int(doc.get('stage_shell_score') or 0)}/100</code></p>"
        f"<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "</body></html>"
    )
    (report_dir / "ui_stage_shell_gate_v1.html").write_text(html_doc, encoding="utf-8")


def run_ui_stage_shell_gate(*, report_dir: Path) -> dict[str, Any]:
    index = _read(INDEX)
    stage = _read(STAGE)
    no_mutating = all(token not in stage for token in ("fetch(", "XMLHttpRequest", "sendBeacon", "POST", "/api/game/command", "/api/game/beta/start"))
    pane_tokens = ("village", "map", "quests", "reports", "more")
    tab_tokens = ("tab_map", "tab_village", "tab_inbox", "tab_reports", "tab_more")
    one_scene_tokens = (
        'data-stage-pane="village"',
        'data-stage-pane="map"',
        'data-stage-pane="quests"',
        'data-stage-pane="reports"',
        'data-stage-pane="more"',
    )
    debug_tokens = ("#actionBar", "#devConsoleBox", "#doctorWrap", "#statusOut", "[data-dev-only=\"1\"]")
    advanced_tokens = ("#heroWrap", "#marketCard", "#allianceCard", "#tickSummaryCard")

    steps = [
        _step("stage_shell_file_exists", STAGE.is_file(), "Stage shell JS file exists."),
        _step("stage_shell_script_loaded", "ui/modules/ui_stage_shell_v26.js" in index, "index.html loads the stage shell."),
        _step("loaded_after_existing_ui_modules", "ui/modules/ui_hotkeys.js" in index and index.find("ui/modules/ui_hotkeys.js") < index.find("ui/modules/ui_stage_shell_v26.js"), "Stage shell loads after existing UI modules."),
        _step("five_primary_panes_defined", all(token in stage for token in pane_tokens) and "PANE_KEYS" in stage, "Five player panes are defined."),
        _step("tabs_bound_to_panes", all(token in stage for token in tab_tokens), "Existing tab ids are bound to shell panes."),
        _step("stage_header_injected", "aurionStageHeader" in stage and "aurionStageTitle" in stage and "aurionStageHint" in stage, "Player stage header is injected."),
        _step("one_scene_css_contract", all(token in stage for token in one_scene_tokens) and "display:none !important" in stage and "display:block !important" in stage, "CSS makes one major scene dominant per selected pane."),
        _step("debug_surfaces_hidden", all(token in stage for token in debug_tokens), "Dev/debug surfaces are hidden in player mode."),
        _step("start_card_hides_after_session", "aurion-player-started" in stage and "#betaRootActions" in stage and "hasPlayer" in stage, "Start hero hides after player/session exists."),
        _step("more_keeps_advanced_systems", all(token in stage for token in advanced_tokens) and 'data-stage-pane="more"' in stage, "Advanced systems remain accessible in More."),
        _step("ui_only_no_network_or_mutation", no_mutating, "Stage shell has no mutating network calls or command endpoints."),
        _step("player_copy_guidance_present", all(copy in stage for copy in ("Build first", "Scout nearby", "Read outcomes", "Advanced systems")), "Panes include short player-facing guidance copy."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step["name"]) for step in steps if not bool(step.get("ok"))]
    verdict = classify_stage_shell(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "stage_shell_score": score,
        "max_score": 100,
        "failed_steps": failed,
        "friction_points": _friction_points(steps),
        "steps": steps,
        "guardrails": [
            "This gate checks player-stage presentation only.",
            "It cannot prove fun, retention, or visual beauty.",
            "It must not mutate Core, game truth-state, service.py, or tick_runner.py.",
        ],
        "determinism": {
            "network": "none",
            "random": False,
            "wall_clock_used_for_truth": False,
            "direct_core_state_mutation": False,
        },
    }
    out_dir = guard_repo_write(Path(report_dir).resolve())
    _write_reports(doc, out_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion UI Stage Shell Gate v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "ui_stage_shell"))
    args = parser.parse_args(argv)
    try:
        doc = run_ui_stage_shell_gate(report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "ui_stage_shell_gate_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "stage_shell_score": doc["stage_shell_score"],
            "failed_steps": doc["failed_steps"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        print(f"[UI_STAGE_SHELL_GATE] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
