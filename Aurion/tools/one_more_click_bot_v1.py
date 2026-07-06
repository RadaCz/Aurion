"""Aurion One More Click Bot v1.

Purpose
-------
Run a deterministic player-proxy check after the 30-minute progression proof.
Autoplayers prove the backend path works. Synthetic Player Lab proves the
first UI surface is not a debug cockpit. This bot asks the next product
question after each meaningful action:

    Did the player receive a result and a visible reason to click one more time?

It does not claim the game is fun. It measures one-more-click readiness:
feedback, next hint, follow-up choice, report/proof path, and UI affordance.

Safety contract
---------------
- no daemon,
- no external network,
- no wall-clock truth,
- no direct Core state mutation,
- no source rewrites,
- writes only workdir + report artifacts.
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.progression_30min_autoplayer_v1 import run_progression_30min

_SCHEMA = "one_more_click_bot_v1"
_READY = "ONE_MORE_CLICK_READY"
_WEAK = "ONE_MORE_CLICK_WEAK"
_BLOCKED = "ONE_MORE_CLICK_BLOCKED"

UI_INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
UI_CORE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
UI_REPORTS = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js"
UI_MAP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"

_COMMAND_TOKENS = ("VILLAGE_BUILD_START", "TRAVEL_START", "MAP_ACTION", "SCOUT")
_STEP_POINTS: dict[str, int] = {
    "progression_base_playable": 10,
    "first_build_result_visible": 10,
    "first_build_next_click_visible": 10,
    "travel_result_visible": 10,
    "travel_next_click_visible": 10,
    "second_build_result_visible": 10,
    "second_build_next_click_visible": 10,
    "ui_next_step_surface_visible": 10,
    "ui_reward_surface_visible": 10,
    "report_proof_path_visible": 10,
}

_PLAYER_MEANING: dict[str, str] = {
    "progression_base_playable": "The longer scripted player run is still playable before one-more-click scoring.",
    "first_build_result_visible": "After the first build, the player gets a readable outcome instead of silence.",
    "first_build_next_click_visible": "After the first build, the player has a next action to click.",
    "travel_result_visible": "After travel/explore, the player gets a readable map result.",
    "travel_next_click_visible": "After travel/explore, the player has another visible direction.",
    "second_build_result_visible": "After the second build/upgrade, the player receives contextual feedback.",
    "second_build_next_click_visible": "After the second build/upgrade, the game still points forward.",
    "ui_next_step_surface_visible": "The web UI has a surface for showing next-step guidance.",
    "ui_reward_surface_visible": "The web UI has a reward surface for making progress feel visible.",
    "report_proof_path_visible": "The player can find report/proof evidence after acting.",
}


def classify_one_more_click(score: int, failed_steps: Sequence[str]) -> str:
    """Return a verdict from score and explicit blockers."""
    score_i = int(score)
    failed = {str(x) for x in failed_steps}
    p0 = {"progression_base_playable", "first_build_result_visible", "first_build_next_click_visible"}
    if score_i >= 90 and not failed:
        return _READY
    if failed & p0 or score_i < 70:
        return _BLOCKED
    return _WEAK


def _read(path: Path) -> str:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"required UI file missing: {p}")
    return p.read_text(encoding="utf-8")


def _feedback_field(feedback: Mapping[str, Any], key: str, field: str) -> str:
    item = feedback.get(key)
    if not isinstance(item, dict):
        return ""
    value = item.get(field)
    return str(value or "").strip()


def _has_player_summary(feedback: Mapping[str, Any], key: str) -> bool:
    text = _feedback_field(feedback, key, "summary")
    if not text:
        return False
    up = text.upper()
    if any(token in up for token in _COMMAND_TOKENS):
        return False
    if text.lower().endswith(" submitted"):
        return False
    return True


def _has_next_hint(feedback: Mapping[str, Any], key: str) -> bool:
    text = _feedback_field(feedback, key, "next_hint")
    if not text:
        return False
    up = text.upper()
    if any(token in up for token in _COMMAND_TOKENS):
        return False
    return any(word in text.lower() for word in ("open", "map", "report", "next", "explore", "build", "choose", "review"))


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    name_s = str(name)
    return {
        "name": name_s,
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(name_s, 0) if ok else 0),
        "detail": str(detail),
        "player_meaning": _PLAYER_MEANING.get(name_s, "One-more-click readiness step."),
        "evidence": dict(evidence or {}),
    }


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for s in steps:
        if bool(s.get("ok")):
            continue
        name = str(s.get("name") or "unknown")
        severity = "P0" if name in {"progression_base_playable", "first_build_result_visible", "first_build_next_click_visible"} else "P1"
        out.append({
            "severity": severity,
            "surface": "one_more_click_flow",
            "summary": f"Player may not have a clear one-more-click path after {name}.",
            "evidence": str(s.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _suggested_fix(name: str) -> str:
    fixes = {
        "progression_base_playable": "Fix the underlying 30-minute progression autoplayer before UI polish.",
        "first_build_result_visible": "Ensure first build last_action_report has player-facing summary and reason/state_delta.",
        "first_build_next_click_visible": "Ensure first build next_hint points to map/reports or a concrete follow-up action.",
        "travel_result_visible": "Ensure travel/map action creates a readable report summary.",
        "travel_next_click_visible": "After travel, show a next nearby tile/report/replay/proof follow-up.",
        "second_build_result_visible": "Ensure second build has contextual copy and visible state change.",
        "second_build_next_click_visible": "After second build, add a concrete next_hint for economy/map continuation.",
        "ui_next_step_surface_visible": "Keep #nextStepPanel or next_hint rendering visible in reports/action surfaces.",
        "ui_reward_surface_visible": "Keep #playerFirstRewardPanel and betaPlayerSetReward wired to the first session flow.",
        "report_proof_path_visible": "Keep report/replay/proof links discoverable in the Reports surface.",
    }
    return fixes.get(str(name), "Add a focused result/next-step/reward UI fix for this friction point.")


def _write_markdown(doc: Mapping[str, Any], path: Path) -> None:
    lines = [
        "# Aurion One More Click Bot v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"One-more-click score: `{doc.get('one_more_click_score')}` / 100",
        f"Ready for human playtest: `{doc.get('ready_for_human_playtest')}`",
        "",
        "## Steps",
        "",
    ]
    for step in doc.get("steps", []):
        if not isinstance(step, dict):
            continue
        mark = "PASS" if step.get("ok") else "FAIL"
        lines.append(f"- `{mark}` **{step.get('name')}** — {step.get('detail')} (+{int(step.get('points') or 0)})")
        if step.get("player_meaning"):
            lines.append(f"  - Player meaning: {step.get('player_meaning')}")
    lines.extend(["", "## Friction points", ""])
    frictions = doc.get("friction_points") if isinstance(doc.get("friction_points"), list) else []
    if not frictions:
        lines.append("- none")
    for item in frictions:
        if isinstance(item, dict):
            lines.append(f"- `{item.get('severity')}` {item.get('summary')} — {item.get('suggested_fix')}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_html(doc: Mapping[str, Any], path: Path) -> None:
    rows: list[str] = []
    for step in doc.get("steps", []):
        if not isinstance(step, dict):
            continue
        mark = "PASS" if step.get("ok") else "FAIL"
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(step.get('name') or ''))}</td>"
            f"<td class='{mark.lower()}'>{mark}</td>"
            f"<td>{html.escape(str(step.get('detail') or ''))}</td>"
            f"<td>{html.escape(str(step.get('player_meaning') or ''))}</td>"
            f"<td>{int(step.get('points') or 0)}</td>"
            "</tr>"
        )
    body = "".join(rows)
    html_doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" /><title>Aurion One More Click Bot</title>
<style>body{{font-family:system-ui;margin:32px;background:#0f172a;color:#e5e7eb}}.card{{border:1px solid #334155;border-radius:16px;padding:18px;background:#111827;margin-bottom:18px}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #334155;padding:10px;text-align:left;vertical-align:top}}th{{color:#93c5fd}}.pass{{color:#86efac;font-weight:800}}.fail{{color:#fca5a5;font-weight:800}}code{{color:#fef3c7}}</style></head>
<body>
<h1>Aurion One More Click Bot v1</h1>
<div class="card"><p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict') or ''))}</code></p><p><b>Score:</b> <code>{int(doc.get('one_more_click_score') or 0)} / 100</code></p><p><b>Ready for human playtest:</b> <code>{html.escape(str(doc.get('ready_for_human_playtest')))}</code></p></div>
<div class="card"><h2>One-more-click path</h2><table><thead><tr><th>Step</th><th>Result</th><th>Detail</th><th>Player meaning</th><th>Points</th></tr></thead><tbody>{body}</tbody></table></div>
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_doc, encoding="utf-8")


def _write_regression_ledger(doc: Mapping[str, Any], report_dir: Path) -> None:
    if doc.get("verdict") == _READY:
        return
    reg_dir = (report_dir / ".." / "regressions").resolve()
    reg_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# One More Click Regression Ledger",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('one_more_click_score')}` / 100",
        "",
    ]
    for item in doc.get("friction_points", []):
        if isinstance(item, dict):
            lines.append(f"- `{item.get('severity')}` {item.get('summary')} — {item.get('suggested_fix')}")
    (reg_dir / "one_more_click_regression_latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_one_more_click(*, workdir: Path, report_dir: Path) -> dict[str, Any]:
    workdir = guard_repo_write(Path(workdir).resolve())
    report_dir = guard_repo_write(Path(report_dir).resolve())
    if workdir.exists():
        shutil.rmtree(workdir)
    report_dir.mkdir(parents=True, exist_ok=True)

    progression_report_dir = report_dir / "progression_30min_source"
    progress = run_progression_30min(workdir=workdir, report_dir=progression_report_dir)
    feedback = progress.get("command_feedback") if isinstance(progress.get("command_feedback"), dict) else {}

    index = _read(UI_INDEX)
    ui_core = _read(UI_CORE)
    ui_reports = _read(UI_REPORTS)
    ui_map = _read(UI_MAP)
    joined_ui = "\n".join((index, ui_core, ui_reports, ui_map))

    steps = [
        _step("progression_base_playable", progress.get("verdict") == "PROGRESSION_30MIN_PLAYABLE", f"progression verdict={progress.get('verdict')}", evidence={"progression_score": progress.get("progression_score")}),
        _step("first_build_result_visible", _has_player_summary(feedback, "after_first_build"), _feedback_field(feedback, "after_first_build", "summary") or "missing first build summary"),
        _step("first_build_next_click_visible", _has_next_hint(feedback, "after_first_build"), _feedback_field(feedback, "after_first_build", "next_hint") or "missing first build next_hint"),
        _step("travel_result_visible", _has_player_summary(feedback, "after_travel"), _feedback_field(feedback, "after_travel", "summary") or "missing travel summary"),
        _step("travel_next_click_visible", _has_next_hint(feedback, "after_travel"), _feedback_field(feedback, "after_travel", "next_hint") or "missing travel next_hint"),
        _step("second_build_result_visible", _has_player_summary(feedback, "after_second_build"), _feedback_field(feedback, "after_second_build", "summary") or "missing second build summary"),
        _step("second_build_next_click_visible", _has_next_hint(feedback, "after_second_build"), _feedback_field(feedback, "after_second_build", "next_hint") or "missing second build next_hint"),
        _step("ui_next_step_surface_visible", ('id="nextStepPanel"' in index) or ("next_hint" in ui_reports), "UI exposes #nextStepPanel or renders last_action_report.next_hint."),
        _step("ui_reward_surface_visible", ('id="playerFirstRewardPanel"' in index and "betaPlayerSetReward" in ui_core), "UI reward panel and reward helper are wired."),
        _step("report_proof_path_visible", all(word in joined_ui.lower() for word in ("report", "proof")) and ("replay" in joined_ui.lower()), "Reports/proof/replay words are present in UI surface."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step["name"]) for step in steps if not bool(step.get("ok"))]
    verdict = classify_one_more_click(score, failed)
    frictions = _friction_points(steps)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _READY,
        "verdict": verdict,
        "one_more_click_score": score,
        "max_score": 100,
        "ready_for_human_playtest": verdict == _READY,
        "failed_steps": failed,
        "friction_points": frictions,
        "steps": steps,
        "source_progression_verdict": progress.get("verdict"),
        "source_progression_scores": {
            "progression_score": progress.get("progression_score"),
            "economy_score": progress.get("economy_score"),
            "decision_score": progress.get("decision_score"),
            "copy_score": progress.get("copy_score"),
            "proof_score": progress.get("proof_score"),
        },
        "guardrails": [
            "This bot cannot prove fun.",
            "This bot only checks whether the next player click is visible after core actions.",
            "Human playtest remains required before public beta decisions.",
        ],
        "determinism": {
            "wall_clock_used_for_truth": False,
            "random": False,
            "network": "local in-process progression HTTP only",
            "direct_core_state_mutation": False,
            "source_writes": "workdir and reports only",
        },
    }
    (report_dir / "one_more_click_report.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    _write_markdown(doc, report_dir / "one_more_click_report.md")
    _write_html(doc, report_dir / "one_more_click_report.html")
    _write_regression_ledger(doc, report_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion One More Click Bot v1")
    parser.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "one_more_click_bot_v1"))
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "one_more_click_bot"))
    args = parser.parse_args(argv)
    try:
        doc = run_one_more_click(workdir=Path(str(args.workdir)), report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "one_more_click_bot_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "one_more_click_score": doc["one_more_click_score"],
            "failed_steps": doc["failed_steps"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[ONE_MORE_CLICK_BOT] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
