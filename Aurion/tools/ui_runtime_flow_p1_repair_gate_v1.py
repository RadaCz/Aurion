"""Aurion UI Runtime Flow P1 Repair Gate v1.

Static deterministic gate for the v33 repair after the real browser v32 run.
It verifies that the two observed runtime failures are addressed in the UI
presentation layer before asking for another headless browser run:

- single_scene_contract
- reports_loop_linked

Layer: UI/OPS verification. No Core/truth/game-state dependency.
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

_SCHEMA = "ui_runtime_flow_p1_repair_gate_v1"
_PASS = "UI_RUNTIME_FLOW_P1_REPAIR_READY"
_NEEDS = "UI_RUNTIME_FLOW_P1_REPAIR_NEEDS_WORK"
_BLOCKED = "UI_RUNTIME_FLOW_P1_REPAIR_BLOCKED"

DIRECTOR = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_director_v28.js"
POLISH = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_polish_v31.js"
RUNTIME_GATE = ROOT / "tools" / "ui_runtime_flow_gate_v1.py"

_STEP_POINTS: dict[str, int] = {
    "director_controls_leftover_dashboard_surfaces": 18,
    "scene_css_forces_main_panels_by_data_scene": 18,
    "map_scene_keeps_mapcard_visible": 12,
    "reports_scene_keeps_reportswrap_visible": 12,
    "runtime_gate_requires_expected_main_panel": 14,
    "runtime_gate_handles_zero_visible_count_explicitly": 8,
    "reports_loop_copy_has_result_proof_replay_next": 12,
    "ui_only_no_backend_calls": 6,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required file missing: {path}")
    return path.read_text(encoding="utf-8")


def _suggested_fix(name: str) -> str:
    fixes = {
        "director_controls_leftover_dashboard_surfaces": "Scene Director must control inbox/POI/advanced leftovers so dashboard panels cannot dominate non-More scenes.",
        "scene_css_forces_main_panels_by_data_scene": "Add data-scene CSS rules that force each scene's main panel visible even when legacy stage CSS races it.",
        "map_scene_keeps_mapcard_visible": "Map scene must keep #mapCard visible and hide reports/inbox leftovers.",
        "reports_scene_keeps_reportswrap_visible": "Reports scene must keep #reportsWrap visible and hide map/POI/inbox leftovers.",
        "runtime_gate_requires_expected_main_panel": "Runtime gate must require each scene's expected main panel, not only a low panel count.",
        "runtime_gate_handles_zero_visible_count_explicitly": "Runtime gate must not treat visible_major_count=0 as fallback 99 via `or 99`.",
        "reports_loop_copy_has_result_proof_replay_next": "Reports polish must visibly include result, proof, replay and next-click language.",
        "ui_only_no_backend_calls": "v33 repair must stay UI-only and must not call backend/command endpoints.",
    }
    return fixes.get(str(name), "Repair the named v33 runtime-flow P1 contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_runtime_flow_p1_repair(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "director_controls_leftover_dashboard_surfaces",
        "scene_css_forces_main_panels_by_data_scene",
        "runtime_gate_requires_expected_main_panel",
        "ui_only_no_backend_calls",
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
        severity = "P0" if classify_runtime_flow_p1_repair(0, [name]) == _BLOCKED else "P1"
        out.append({
            "severity": severity,
            "surface": "ui_runtime_flow_p1_repair",
            "summary": f"v33 runtime-flow repair issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    out = guard_repo_write(report_dir.resolve())
    out.mkdir(parents=True, exist_ok=True)
    (out / "ui_runtime_flow_p1_repair_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    lines = [
        "# Aurion UI Runtime Flow P1 Repair Gate v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('runtime_flow_p1_repair_score')}` / 100",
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
    (out / "ui_runtime_flow_p1_repair_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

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
        "<!doctype html><html><head><meta charset='utf-8'><title>Aurion UI Runtime Flow P1 Repair Gate</title>"
        "<style>body{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}.ok{color:#86efac}.bad{color:#fca5a5}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}</style>"
        "</head><body><h1>Aurion UI Runtime Flow P1 Repair Gate v1</h1>"
        f"<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p>"
        f"<p><b>Score:</b> <code>{int(doc.get('runtime_flow_p1_repair_score') or 0)}/100</code></p>"
        f"<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "</body></html>"
    )
    (out / "ui_runtime_flow_p1_repair_gate_v1.html").write_text(html_doc, encoding="utf-8")


def run_ui_runtime_flow_p1_repair_gate(*, report_dir: Path) -> dict[str, Any]:
    director = _read(DIRECTOR)
    polish = _read(POLISH)
    runtime = _read(RUNTIME_GATE)
    no_backend = all(token not in director + polish for token in ("fetch(", "XMLHttpRequest", "sendBeacon", "/api/game/command", "/api/game/beta/start"))

    steps = [
        _step(
            "director_controls_leftover_dashboard_surfaces",
            all(token in director for token in ("LEFTOVER_DASHBOARD_SURFACES", "dungeonNearbyBox", "inboxWrap", "inboxCard", "applyLegacyLeftoverLayout")),
            "Scene Director controls old POI/inbox/advanced leftovers that appeared in runtime screenshots.",
        ),
        _step(
            "scene_css_forces_main_panels_by_data_scene",
            all(token in director for token in ('data-scene="village"', 'data-scene="map"', 'data-scene="quests"', 'data-scene="reports"')),
            "Director CSS has explicit data-scene fallback rules for primary panels.",
        ),
        _step("map_scene_keeps_mapcard_visible", 'data-scene="map"] #mapCard' in director and 'data-scene="map"] #inboxWrap' in director, "Map scene explicitly shows #mapCard and hides inbox leftovers."),
        _step("reports_scene_keeps_reportswrap_visible", 'data-scene="reports"] #reportsWrap' in director and 'data-scene="reports"] #activityCard' in director, "Reports scene explicitly shows #reportsWrap and support report surfaces."),
        _step("runtime_gate_requires_expected_main_panel", "_EXPECTED_MAIN_BY_SCENE" in runtime and "_scene_has_expected_main" in runtime, "Runtime gate now requires the expected main panel per scene."),
        _step("runtime_gate_handles_zero_visible_count_explicitly", "visible_major_count\") is not None" in runtime and "visible_major_count\") or 99" not in runtime, "Runtime gate handles visible_major_count=0 explicitly instead of defaulting to 99."),
        _step("reports_loop_copy_has_result_proof_replay_next", all(token in polish for token in ("Result, proof, replay and next choice.", "Next click", "result needs evidence")), "Reports polish contains visible result/proof/replay/next copy."),
        _step("ui_only_no_backend_calls", no_backend, "v33 repair remains UI-only with no backend/command calls."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step.get("name")) for step in steps if not bool(step.get("ok"))]
    verdict = classify_runtime_flow_p1_repair(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "runtime_flow_p1_repair_score": score,
        "failed_steps": failed,
        "steps": steps,
        "friction_points": _friction_points(steps),
        "repaired_v32_failed_steps": ["single_scene_contract", "reports_loop_linked"],
        "side_effects": ["DOM presentation only", "reports/ui_runtime_flow_p1_repair/*"],
    }
    _write_reports(doc, report_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion UI Runtime Flow P1 Repair Gate v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "ui_runtime_flow_p1_repair"))
    args = parser.parse_args(argv)
    try:
        doc = run_ui_runtime_flow_p1_repair_gate(report_dir=Path(str(args.report_dir)))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[UI_RUNTIME_FLOW_P1_REPAIR_GATE] ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"{doc['verdict']}, score {doc['runtime_flow_p1_repair_score']}/100")
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
