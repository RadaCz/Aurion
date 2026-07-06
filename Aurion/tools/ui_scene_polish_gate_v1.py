"""Aurion UI Scene Polish Gate v1.

Static, deterministic gate for v29/v30/v31 scene polish. It verifies the
browser-facing polish layer stays presentation-only and gives Village, Map,
Quest and Report scenes player-readable guidance without touching Core/game
truth.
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

_SCHEMA = "ui_scene_polish_gate_v1"
_PASS = "SCENE_POLISH_READY"
_NEEDS = "SCENE_POLISH_NEEDS_P1_POLISH"
_BLOCKED = "SCENE_POLISH_BLOCKED"

INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
DIRECTOR = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_director_v28.js"
POLISH = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_polish_v31.js"

_STEP_POINTS: dict[str, int] = {
    "polish_file_exists": 8,
    "polish_loaded_after_director": 10,
    "village_first_scene_polish": 14,
    "map_first_scene_polish": 14,
    "quest_report_reward_polish": 16,
    "ui_only_no_network_or_command": 12,
    "observer_and_refresh_present": 8,
    "scene_actions_use_scene_director": 6,
    "player_copy_present": 6,
    "public_api_object_present": 6,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required UI polish file missing: {path}")
    return path.read_text(encoding="utf-8")


def _suggested_fix(name: str) -> str:
    fixes = {
        "polish_file_exists": "Keep clients/game_api/web_ui/ui/modules/ui_scene_polish_v31.js in the game UI bundle.",
        "polish_loaded_after_director": "Load ui_scene_polish_v31.js after ui_scene_director_v28.js in index.html.",
        "village_first_scene_polish": "Village scene must have a first-loop panel with build, queue/report and map/report continuation copy.",
        "map_first_scene_polish": "Map scene must have a first-loop panel with select nearby, scout/travel and report outcome copy.",
        "quest_report_reward_polish": "Quest and Report scenes must explain goal, reward, proof and next-choice flow.",
        "ui_only_no_network_or_command": "Scene polish must remain DOM-only and must not call backend or command endpoints.",
        "observer_and_refresh_present": "Use MutationObserver and bounded refresh because legacy modules render asynchronously.",
        "scene_actions_use_scene_director": "Scene action buttons should switch scenes through AurionSceneDirector or AurionStageShell only.",
        "player_copy_present": "Scene polish must contain short player-facing text for all three requested surfaces.",
        "public_api_object_present": "Expose window.AurionScenePolish for browser verification.",
    }
    return fixes.get(str(name), "Repair the named scene polish contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_scene_polish(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "polish_file_exists",
        "polish_loaded_after_director",
        "village_first_scene_polish",
        "map_first_scene_polish",
        "quest_report_reward_polish",
        "ui_only_no_network_or_command",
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
        severity = "P0" if classify_scene_polish(0, [name]) == _BLOCKED else "P1"
        out.append({
            "severity": severity,
            "surface": "ui_scene_polish",
            "summary": f"Scene polish contract issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "ui_scene_polish_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    lines = [
        "# Aurion UI Scene Polish Gate v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('scene_polish_score')}` / 100",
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
    (report_dir / "ui_scene_polish_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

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
        "<!doctype html><html><head><meta charset='utf-8'><title>Aurion UI Scene Polish Gate</title>"
        "<style>body{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}.ok{color:#86efac}.bad{color:#fca5a5}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}</style>"
        "</head><body><h1>Aurion UI Scene Polish Gate v1</h1>"
        f"<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p>"
        f"<p><b>Score:</b> <code>{int(doc.get('scene_polish_score') or 0)}/100</code></p>"
        f"<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "</body></html>"
    )
    (report_dir / "ui_scene_polish_gate_v1.html").write_text(html_doc, encoding="utf-8")


def run_ui_scene_polish_gate(*, report_dir: Path) -> dict[str, Any]:
    guard_repo_write(Path(report_dir).resolve())
    index = _read(INDEX)
    _read(DIRECTOR)
    polish = _read(POLISH)
    director_pos = index.find("ui/modules/ui_scene_director_v28.js")
    polish_pos = index.find("ui/modules/ui_scene_polish_v31.js")
    no_network_tokens = ("fetch(", "XMLHttpRequest", "sendBeacon", "/api/game/command", "/api/game/beta/start", "navigator.sendBeacon")
    no_network = all(token not in polish for token in no_network_tokens)
    village_tokens = ("aurionVillageFirstScenePolish", "polishVillageScene", "Build the village", "Pick a pad", "Start one build")
    map_tokens = ("aurionMapFirstScenePolish", "polishMapScene", "Explore one nearby tile", "Scout or travel", "Check the outcome")
    reward_tokens = ("aurionQuestRewardPolish", "aurionReportRewardPolish", "polishQuestReportReward", "Reward after action", "Result, proof, replay and next choice")
    copy_tokens = ("Village first scene", "Map first scene", "Quest reward path", "Report reward path")

    steps = [
        _step("polish_file_exists", POLISH.is_file(), "Scene polish JS file exists."),
        _step("polish_loaded_after_director", director_pos >= 0 and polish_pos > director_pos, "index.html loads scene polish after the v28 scene director."),
        _step("village_first_scene_polish", all(token in polish for token in village_tokens), "Village first scene has build/queue/report continuation guidance."),
        _step("map_first_scene_polish", all(token in polish for token in map_tokens), "Map first scene has nearby tile/explore/report guidance."),
        _step("quest_report_reward_polish", all(token in polish for token in reward_tokens), "Quest and Report scenes expose reward/proof/next-choice guidance."),
        _step("ui_only_no_network_or_command", no_network, "Scene polish contains no backend or command endpoint calls."),
        _step("observer_and_refresh_present", "MutationObserver" in polish and "setInterval" in polish and "1200" in polish, "Scene polish re-applies after late DOM rendering."),
        _step("scene_actions_use_scene_director", "AurionSceneDirector.setScene" in polish and "AurionStageShell.setPane" in polish and "data-scene-polish-action" in polish, "Scene buttons route through existing scene owners."),
        _step("player_copy_present", all(token in polish for token in copy_tokens), "All requested surfaces have player-facing copy."),
        _step("public_api_object_present", "window.AurionScenePolish" in polish and "version: VERSION" in polish, "Browser can verify the scene polish object."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step.get("name")) for step in steps if not step.get("ok")]
    verdict = classify_scene_polish(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "scene_polish_score": score,
        "failed_steps": failed,
        "steps": steps,
        "friction_points": _friction_points(steps),
        "surfaces": ["village_first_scene", "map_first_scene", "quest_reward", "report_reward"],
        "side_effects": ["DOM presentation only", "reports/ui_scene_polish/*"],
    }
    _write_reports(doc, Path(report_dir))
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion UI Scene Polish Gate v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "ui_scene_polish"))
    args = parser.parse_args(argv)
    try:
        doc = run_ui_scene_polish_gate(report_dir=Path(str(args.report_dir)))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[UI_SCENE_POLISH_GATE] ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"{doc['verdict']}, score {doc['scene_polish_score']}/100")
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
