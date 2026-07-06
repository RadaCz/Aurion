"""Aurion UI Scene Director Gate v1.

Static, deterministic gate for the v28 scene director. It verifies that the
/browser-facing layout authority exists, stays UI-only, observes dynamic DOM
changes, and defines one active player scene at a time over the legacy UI.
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

_SCHEMA = "ui_scene_director_gate_v1"
_PASS = "GAME_SCENE_DIRECTOR_READY"
_NEEDS = "GAME_SCENE_DIRECTOR_NEEDS_P1_POLISH"
_BLOCKED = "GAME_SCENE_DIRECTOR_BLOCKED"

INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
STAGE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_stage_shell_v26.js"
DIRECTOR = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_director_v28.js"

_STEP_POINTS: dict[str, int] = {
    "director_file_exists": 8,
    "director_loaded_after_stage_shell": 8,
    "five_scene_model_defined": 10,
    "single_scene_layout_function": 10,
    "mutation_observer_present": 10,
    "interval_refresh_present": 6,
    "ui_only_no_network_or_command": 12,
    "scene_dom_contract_present": 10,
    "start_and_dev_surfaces_controlled": 8,
    "more_preserves_advanced_surfaces": 8,
    "public_api_object_present": 5,
    "player_copy_present": 5,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required UI file missing: {path}")
    return path.read_text(encoding="utf-8")


def _suggested_fix(name: str) -> str:
    fixes = {
        "director_file_exists": "Keep clients/game_api/web_ui/ui/modules/ui_scene_director_v28.js in the public UI bundle.",
        "director_loaded_after_stage_shell": "Load ui_scene_director_v28.js after ui_stage_shell_v26.js in index.html.",
        "five_scene_model_defined": "Keep village/map/quests/reports/more as the only primary player scenes.",
        "single_scene_layout_function": "Director must expose applySceneLayout and set body[data-scene] to one scene.",
        "mutation_observer_present": "Use MutationObserver so late-rendered legacy panels cannot re-open the dashboard.",
        "interval_refresh_present": "Keep a bounded periodic refresh because legacy modules render asynchronously.",
        "ui_only_no_network_or_command": "Director must stay DOM-only and must not call backend or command endpoints.",
        "scene_dom_contract_present": "Scene layout must mark visible/hidden panels with deterministic classes and hidden attributes.",
        "start_and_dev_surfaces_controlled": "Start cards and developer surfaces must be controlled by player/session and dev mode.",
        "more_preserves_advanced_surfaces": "More must preserve Hero, Market, Alliance and tick summary access.",
        "public_api_object_present": "Expose window.AurionSceneDirector for browser manual verification.",
        "player_copy_present": "Each scene needs short player-facing copy explaining what to do.",
    }
    return fixes.get(str(name), "Repair the named scene director contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_scene_director(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "director_file_exists",
        "director_loaded_after_stage_shell",
        "five_scene_model_defined",
        "single_scene_layout_function",
        "mutation_observer_present",
        "ui_only_no_network_or_command",
        "scene_dom_contract_present",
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
        severity = "P0" if classify_scene_director(0, [name]) == _BLOCKED else "P1"
        out.append({
            "severity": severity,
            "surface": "game_scene_director",
            "summary": f"Game scene director issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "ui_scene_director_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    lines = [
        "# Aurion UI Scene Director Gate v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('scene_director_score')}` / 100",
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
    (report_dir / "ui_scene_director_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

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
        "<!doctype html><html><head><meta charset='utf-8'><title>Aurion UI Scene Director Gate</title>"
        "<style>body{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}.ok{color:#86efac}.bad{color:#fca5a5}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}</style>"
        "</head><body><h1>Aurion UI Scene Director Gate v1</h1>"
        f"<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p>"
        f"<p><b>Score:</b> <code>{int(doc.get('scene_director_score') or 0)}/100</code></p>"
        f"<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "</body></html>"
    )
    (report_dir / "ui_scene_director_gate_v1.html").write_text(html_doc, encoding="utf-8")


def run_ui_scene_director_gate(*, report_dir: Path) -> dict[str, Any]:
    index = _read(INDEX)
    stage = _read(STAGE)
    director = _read(DIRECTOR)
    scene_tokens = ('village', 'map', 'quests', 'reports', 'more')
    main_panel_tokens = ('villageSceneCard', 'villageHomeCard', 'mapCard', 'questsCard', 'reportsWrap')
    advanced_tokens = ('heroWrap', 'marketCard', 'allianceCard', 'tickSummaryCard')
    no_network_tokens = ("fetch(", "XMLHttpRequest", "sendBeacon", "/api/game/command", "/api/game/beta/start")
    no_network = all(token not in director for token in no_network_tokens)
    stage_pos = index.find("ui/modules/ui_stage_shell_v26.js")
    director_pos = index.find("ui/modules/ui_scene_director_v28.js")

    steps = [
        _step("director_file_exists", DIRECTOR.is_file(), "Scene director JS file exists."),
        _step("director_loaded_after_stage_shell", stage_pos >= 0 and director_pos > stage_pos, "index.html loads scene director after the v26 stage shell."),
        _step("five_scene_model_defined", "SCENES" in director and all(token in director for token in scene_tokens), "Director defines the five primary player scenes."),
        _step("single_scene_layout_function", "applySceneLayout" in director and "data-scene" in director and "setScene" in director, "Director exposes one-scene layout application."),
        _step("mutation_observer_present", "MutationObserver" in director and "observe(document.body" in director, "Director observes late-rendered legacy DOM."),
        _step("interval_refresh_present", "setInterval" in director and "1000" in director, "Director periodically re-applies the scene layout."),
        _step("ui_only_no_network_or_command", no_network, "Director contains no backend calls or command endpoint calls."),
        _step("scene_dom_contract_present", all(token in director for token in main_panel_tokens) and "aurion-scene-director-hidden" in director and "hidden" in director, "Director marks visible and hidden scene panels deterministically."),
        _step("start_and_dev_surfaces_controlled", all(token in director for token in ("START_SURFACES", "DEV_SURFACES", "hasPlayer", "devMode")), "Start and developer surfaces are controlled by player and dev state."),
        _step("more_preserves_advanced_surfaces", all(token in director for token in advanced_tokens) and "SCENES.more" not in director, "Advanced surfaces remain preserved through the More scene."),
        _step("public_api_object_present", "window.AurionSceneDirector" in director and ("version: 'v28'" in director or "version: 'v33-runtime-p1-repair'" in director), "Manual browser verification object is exposed."),
        _step("player_copy_present", all(copy in director for copy in ("Build and upgrade", "Pick a nearby tile", "Use quests", "Read what happened", "Advanced systems")), "Each scene has short player-facing guidance."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step["name"]) for step in steps if not bool(step.get("ok"))]
    verdict = classify_scene_director(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "scene_director_score": score,
        "max_score": 100,
        "failed_steps": failed,
        "friction_points": _friction_points(steps),
        "steps": steps,
        "contracts": {
            "scene_count": 5,
            "primary_scenes": list(scene_tokens),
            "loaded_after_stage_shell": bool(stage_pos >= 0 and director_pos > stage_pos),
            "stage_shell_present": "window.AurionStageShell" in stage,
        },
        "guardrails": [
            "This gate checks scene presentation only.",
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
    parser = argparse.ArgumentParser(description="Run Aurion UI Scene Director Gate v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "ui_scene_director"))
    args = parser.parse_args(argv)
    try:
        doc = run_ui_scene_director_gate(report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "ui_scene_director_gate_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "scene_director_score": doc["scene_director_score"],
            "failed_steps": doc["failed_steps"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        print(f"[UI_SCENE_DIRECTOR_GATE] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
