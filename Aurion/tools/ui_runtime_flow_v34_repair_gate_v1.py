"""Aurion UI Runtime Flow v34 Repair Gate.

Static deterministic gate for the v34 runtime-flow repair. It verifies that the
known Windows browser failures from v33 are addressed at the UI/ops layer:

- single_scene_contract: a visible runtime loop panel plus hard main-panel
  visibility for Village/Map/Quests/Reports/More.
- reports_loop_linked: explicit Result / proof / replay / next click copy.
- no_console_or_page_errors: unsafe direct dungeonOut innerText writes guarded.

This gate does not replace RUN_UI_RUNTIME_FLOW_GATE.cmd. It proves the patch is
wired; the browser runtime gate remains the final evidence.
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

_SCHEMA = "ui_runtime_flow_v34_repair_gate_v1"
_PASS = "UI_RUNTIME_FLOW_V34_REPAIR_READY"
_NEEDS = "UI_RUNTIME_FLOW_V34_REPAIR_NEEDS_P1"
_BLOCKED = "UI_RUNTIME_FLOW_V34_REPAIR_BLOCKED"

DIRECTOR = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_director_v28.js"
POLISH = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_polish_v31.js"
RUNTIME_GATE = ROOT / "tools" / "ui_runtime_flow_gate_v1.py"
WEB_CORE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
TG_CORE = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "ui_core_impl.js"

_STEP_POINTS: dict[str, int] = {
    "runtime_loop_panel_present": 16,
    "hard_scene_main_visibility_present": 16,
    "reports_result_proof_replay_next_copy": 14,
    "unsafe_dungeon_innertext_guarded": 14,
    "runtime_gate_tracks_loop_panel": 12,
    "runtime_gate_child_visibility_fallback": 10,
    "runtime_gate_expected_main_allows_repair_panel": 8,
    "ui_only_no_new_network_or_command": 10,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required file missing: {path}")
    return path.read_text(encoding="utf-8")


def _suggested_fix(name: str) -> str:
    fixes = {
        "runtime_loop_panel_present": "Keep #aurionRuntimeSceneLoopPanel in the Scene Director and update it per scene.",
        "hard_scene_main_visibility_present": "Keep forceMainPanelVisible/applySceneMainHardening so late legacy DOM cannot hide active scene mains.",
        "reports_result_proof_replay_next_copy": "Reports copy must contain Result, proof, replay and next click so runtime gate can prove the loop.",
        "unsafe_dungeon_innertext_guarded": "Guard direct window.__AURION_$('dungeonOut').innerText writes before assignment.",
        "runtime_gate_tracks_loop_panel": "Runtime flow gate must include aurionRuntimeSceneLoopPanel in major panel visibility probes.",
        "runtime_gate_child_visibility_fallback": "Runtime flow gate visible() must support visible child fallback for legacy wrappers.",
        "runtime_gate_expected_main_allows_repair_panel": "Runtime flow gate must allow the runtime loop panel as a valid repair surface for map/reports.",
        "ui_only_no_new_network_or_command": "v34 repair must remain UI/ops-only and avoid new fetch/command behavior in director/polish.",
    }
    return fixes.get(str(name), "Repair the named runtime-flow v34 contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_v34_repair(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "runtime_loop_panel_present",
        "hard_scene_main_visibility_present",
        "reports_result_proof_replay_next_copy",
        "unsafe_dungeon_innertext_guarded",
        "runtime_gate_tracks_loop_panel",
        "ui_only_no_new_network_or_command",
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
        severity = "P0" if classify_v34_repair(0, [name]) == _BLOCKED else "P1"
        out.append({
            "severity": severity,
            "surface": "ui_runtime_flow_v34_repair",
            "summary": f"v34 runtime flow repair issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    safe = guard_repo_write(report_dir.resolve())
    safe.mkdir(parents=True, exist_ok=True)
    (safe / "ui_runtime_flow_v34_repair_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    lines = [
        "# Aurion UI Runtime Flow v34 Repair Gate",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('v34_repair_score')}` / 100",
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
    (safe / "ui_runtime_flow_v34_repair_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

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
        "<!doctype html><html><head><meta charset='utf-8'><title>Aurion v34 Runtime Flow Repair</title>"
        "<style>body{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}.ok{color:#86efac}.bad{color:#fca5a5}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}</style>"
        "</head><body><h1>Aurion UI Runtime Flow v34 Repair Gate</h1>"
        f"<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p>"
        f"<p><b>Score:</b> <code>{int(doc.get('v34_repair_score') or 0)}/100</code></p>"
        f"<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "</body></html>"
    )
    (safe / "ui_runtime_flow_v34_repair_gate_v1.html").write_text(html_doc, encoding="utf-8")


def run_v34_repair_gate(*, report_dir: Path) -> dict[str, Any]:
    director = _read(DIRECTOR)
    polish = _read(POLISH)
    runtime_gate = _read(RUNTIME_GATE)
    web_core = _read(WEB_CORE)
    tg_core = _read(TG_CORE)
    no_network_tokens = ("fetch(", "XMLHttpRequest", "sendBeacon", "/api/game/command", "/api/game/beta/start")
    no_new_network = all(token not in director for token in no_network_tokens) and all(token not in polish for token in no_network_tokens)
    unsafe_direct = 'window.__AURION_$("dungeonOut").innerText' in web_core or 'window.__AURION_$("dungeonOut").innerText' in tg_core

    steps = [
        _step(
            "runtime_loop_panel_present",
            "RUNTIME_LOOP_COPY" in director and "aurionRuntimeSceneLoopPanel" in director and "updateRuntimeLoopPanel" in director,
            "Scene Director exposes a visible per-scene runtime loop panel.",
        ),
        _step(
            "hard_scene_main_visibility_present",
            "forceMainPanelVisible" in director and "applySceneMainHardening" in director and "data-scene=\"map\"" in director,
            "Scene Director hardens active main panel visibility for late legacy layout changes.",
        ),
        _step(
            "reports_result_proof_replay_next_copy",
            all(token in polish for token in ("Result", "proof", "replay", "Next click")),
            "Reports polish contains Result / proof / replay / next click copy.",
        ),
        _step(
            "unsafe_dungeon_innertext_guarded",
            not unsafe_direct and "dungeonOutOk" in web_core and "dungeonOutErr" in web_core,
            "Direct dungeonOut innerText assignments are guarded before assignment.",
        ),
        _step(
            "runtime_gate_tracks_loop_panel",
            "aurionRuntimeSceneLoopPanel" in runtime_gate and "_MAJOR_PANEL_IDS" in runtime_gate,
            "Runtime flow gate tracks the repair panel as a visible player surface.",
        ),
        _step(
            "runtime_gate_child_visibility_fallback",
            "baseVisible" in runtime_gate and "Array.from(el.children" in runtime_gate,
            "Runtime flow gate supports visible child fallback for legacy wrappers.",
        ),
        _step(
            "runtime_gate_expected_main_allows_repair_panel",
            '"map": ("mapCard", "aurionRuntimeSceneLoopPanel")' in runtime_gate and '"reports": ("reportsWrap", "aurionRuntimeSceneLoopPanel")' in runtime_gate,
            "Runtime flow gate accepts the visible repair panel as a valid map/reports runtime surface.",
        ),
        _step(
            "ui_only_no_new_network_or_command",
            no_new_network,
            "v34 repair stays DOM-only and adds no command/backend calls to Director/Polish.",
        ),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step.get("name")) for step in steps if not step.get("ok")]
    verdict = classify_v34_repair(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "v34_repair_score": score,
        "failed_steps": failed,
        "steps": steps,
        "friction_points": _friction_points(steps),
        "targets": ["single_scene_contract", "reports_loop_linked", "no_console_or_page_errors"],
        "side_effects": ["DOM presentation", "report artifacts"],
    }
    _write_reports(doc, Path(report_dir))
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion UI Runtime Flow v34 Repair Gate")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "ui_runtime_flow_v34_repair"))
    args = parser.parse_args(argv)
    try:
        doc = run_v34_repair_gate(report_dir=Path(str(args.report_dir)))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[UI_RUNTIME_FLOW_V34_REPAIR_GATE] ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"{doc['verdict']}, score {doc['v34_repair_score']}/100")
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
