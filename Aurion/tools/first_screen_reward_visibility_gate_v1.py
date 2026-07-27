"""Aurion First Screen + Reward Visibility Gate v1.

A deterministic static gate for the first game screen and reward surfaces.
It verifies the public player surface has one obvious CTA, a first route, reward
hook wiring, next-step surface, and report/proof reward path.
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
from tools.play_client_bundle_v1 import claim_reward_in_bundle, read_canonical_play_client

_SCHEMA = "first_screen_reward_visibility_gate_v1"
_PASS = "FIRST_SCREEN_REWARD_VISIBILITY_PASS"
_NEEDS = "FIRST_SCREEN_REWARD_VISIBILITY_NEEDS_P1_POLISH"
_BLOCKED = "FIRST_SCREEN_REWARD_VISIBILITY_BLOCKED"

INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
PLAY_HTML = ROOT / "aurion_web" / "play.html"
UI_CORE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
UI_REPORTS = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js"
UI_PROOF_STRIP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_proof_strip.js"

_STEP_POINTS: dict[str, int] = {
    "single_primary_start_cta": 12,
    "cta_before_developer_tools": 12,
    "first_ten_minutes_plan": 12,
    "reward_panel_dom": 10,
    "reward_helper_defined": 10,
    "reward_hook_called_after_start": 10,
    "next_step_panel_dom": 8,
    "last_action_report_panel_dom": 8,
    "export_proof_panel_dom": 6,
    "proof_strip_reward_path": 6,
    "reports_next_hint_rendering": 6,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required UI file missing: {path}")
    return path.read_text(encoding="utf-8")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {"name": str(name), "ok": bool(ok), "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0), "detail": str(detail), "suggested_fix": _suggested_fix(name), "evidence": dict(evidence or {})}


def classify_first_screen(
    score: int,
    failed_steps: Sequence[str],
    *,
    canonical_play: bool | None = None,
) -> str:
    failed = {str(x) for x in failed_steps}
    play_failed = {x for x in failed if x.startswith("play_html_")}
    use_play = PLAY_HTML.is_file() if canonical_play is None else bool(canonical_play)
    if use_play:
        if play_failed:
            return _BLOCKED
        if not failed:
            return _PASS
    blockers = {"single_primary_start_cta", "cta_before_developer_tools", "reward_hook_called_after_start"}
    if int(score) >= 90 and not failed:
        return _PASS
    if failed & blockers or int(score) < 70:
        return _BLOCKED
    return _NEEDS


def _suggested_fix(name: str) -> str:
    fixes = {
        "single_primary_start_cta": "Keep exactly one dominant #btnStartGuest player CTA on the first surface.",
        "cta_before_developer_tools": "Render player CTA before Developer tools in the first screen flow.",
        "first_ten_minutes_plan": "Keep #first10MinPlan with village/farm/map/travel path.",
        "reward_panel_dom": "Keep #playerFirstRewardPanel in index.html.",
        "reward_helper_defined": "Keep betaPlayerSetReward in ui_core_impl.js.",
        "reward_hook_called_after_start": "Call betaPlayerFirstGoalStarted after successful guest start/session creation.",
        "next_step_panel_dom": "Keep #nextStepPanel visible for next_hint rendering.",
        "last_action_report_panel_dom": "Keep #lastActionReportPanel for after-action feedback.",
        "export_proof_panel_dom": "Keep #exportProofPanel for player proof/export path.",
        "proof_strip_reward_path": "Keep proof strip reward/next sections visible in UI proof module or DOM.",
        "reports_next_hint_rendering": "Keep last_action_report.next_hint rendering in Reports UI.",
    }
    return fixes.get(str(name), "Repair the named first-screen/reward surface.")


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for step in steps:
        if bool(step.get("ok")):
            continue
        name = str(step.get("name") or "unknown")
        severity = "P0" if name in {"single_primary_start_cta", "cta_before_developer_tools", "reward_hook_called_after_start"} else "P1"
        out.append({"severity": severity, "surface": "first_screen_reward", "summary": f"First screen/reward visibility issue: {name}", "evidence": str(step.get("detail") or ""), "suggested_fix": _suggested_fix(name)})
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "first_screen_reward_visibility_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    lines = ["# Aurion First Screen + Reward Visibility Gate v1", "", f"Verdict: `{doc.get('verdict')}`", f"Score: `{doc.get('first_screen_reward_score')}` / 100", "", "## Steps", ""]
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
    (report_dir / "first_screen_reward_visibility_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    rows = []
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            cls = "ok" if step.get("ok") else "bad"
            rows.append("<tr>" + f"<td class='{cls}'>{html.escape('PASS' if step.get('ok') else 'FAIL')}</td>" + f"<td>{html.escape(str(step.get('name') or ''))}</td>" + f"<td>{html.escape(str(step.get('detail') or ''))}</td>" + f"<td>{int(step.get('points') or 0)}</td>" + "</tr>")
    html_doc = f"""<!doctype html><html><head><meta charset='utf-8'><title>Aurion First Screen Reward Gate</title><style>body{{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}}.ok{{color:#86efac}}.bad{{color:#fca5a5}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}}</style></head><body><h1>Aurion First Screen + Reward Visibility Gate v1</h1><p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p><p><b>Score:</b> <code>{int(doc.get('first_screen_reward_score') or 0)}/100</code></p><table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table></body></html>"""
    (report_dir / "first_screen_reward_visibility_gate_v1.html").write_text(html_doc, encoding="utf-8")


def _play_html_steps() -> list[dict[str, Any]]:
    if not PLAY_HTML.is_file():
        return []
    bundle = read_canonical_play_client()
    return [
        # UI diet consolidated #flowboard/#first10MinPlan/#playerFirstRewardPanel/#nextStepPanel into
        # the taskmaster dock (flow CTA + current_goal), quest rail (progression), and victory moment
        # (reward). Assert those surfaces (verified live: taskmaster CTA + current_goal render fresh).
        _step("play_html_flowboard", "taskmasterDock" in bundle and "doFlowAction" in bundle and "current_goal" in bundle, "Canonical play client has the server flow CTA (taskmaster dock)."),
        _step("play_html_auto_start", "/api/game/beta/start" in bundle, "Canonical play client auto-starts guest session."),
        _step("play_html_first_plan", "quest_rail" in bundle and "current_goal" in bundle, "Canonical client shows progressive guidance (quest rail + current goal)."),
        _step("play_html_reward_panel", 'id="victoryMoment"' in bundle and claim_reward_in_bundle(bundle), "Canonical client surfaces the reward moment (victory card + claim CTA)."),
        _step("play_html_reward_hook", "betaPlayerFirstGoalStarted" in bundle, "Canonical start flow triggers first-goal panel."),
        _step("play_html_next_step", "current_goal" in bundle and "next_hint" in bundle, "Canonical client renders the next-step hint (taskmaster current goal + next_hint)."),
        _step("play_html_claim_secondary", claim_reward_in_bundle(bundle), "Canonical client can show claim-reward button on flow board."),
    ]


def run_first_screen_reward_gate(*, report_dir: Path) -> dict[str, Any]:
    index = _read(INDEX)
    ui_core = _read(UI_CORE)
    ui_reports = _read(UI_REPORTS)
    ui_proof = _read(UI_PROOF_STRIP) if UI_PROOF_STRIP.is_file() else ""
    pos_cta = index.find('id="btnStartGuest"')
    pos_dev = index.find("Developer tools")
    steps = _play_html_steps() + [
        _step("single_primary_start_cta", index.count('id="btnStartGuest"') == 1 and "Založit vesnici" in index, "There is one dominant guest-start CTA."),
        _step("cta_before_developer_tools", pos_cta >= 0 and pos_dev >= 0 and pos_cta < pos_dev, "Player CTA appears before Developer tools."),
        _step("first_ten_minutes_plan", 'id="first10MinPlan"' in index and all(x in index for x in ("Vesnice", "Farma", "Mapa", "Výprava")), "First ten minutes plan is visible."),
        _step("reward_panel_dom", 'id="playerFirstRewardPanel"' in index, "Reward panel DOM exists."),
        _step("reward_helper_defined", "function betaPlayerSetReward" in ui_core or "betaPlayerSetReward" in ui_core, "Reward helper is defined."),
        _step("reward_hook_called_after_start", "betaPlayerFirstGoalStarted" in ui_core and "betaPlayerSetReward" in ui_core, "Successful start flow can show the first reward."),
        _step("next_step_panel_dom", 'id="nextStepPanel"' in index, "Next-step panel exists."),
        _step("last_action_report_panel_dom", 'id="lastActionReportPanel"' in index, "Last-action report panel exists."),
        _step("export_proof_panel_dom", 'id="exportProofPanel"' in index, "Export proof panel exists."),
        _step("proof_strip_reward_path", ("proofStripReward" in index or "proofStripReward" in ui_proof) and ("proofStripNext" in index or "proofStripNext" in ui_proof), "Proof strip has reward and next sections."),
        _step("reports_next_hint_rendering", "next_hint" in ui_reports and "lastActionReportPanel" in ui_reports, "Reports UI renders next_hint into an after-action surface."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step["name"]) for step in steps if not bool(step.get("ok"))]
    verdict = classify_first_screen(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "first_screen_reward_score": score,
        "max_score": 100,
        "failed_steps": failed,
        "friction_points": _friction_points(steps),
        "steps": steps,
        "guardrails": ["This gate checks first-screen/reward visibility only.", "It cannot prove fun or visual beauty.", "Human playtest remains required."],
        "determinism": {"network": "none", "random": False, "wall_clock_used_for_truth": False, "direct_core_state_mutation": False},
    }
    out_dir = guard_repo_write(Path(report_dir).resolve())
    _write_reports(doc, out_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion First Screen + Reward Visibility Gate v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "first_screen_reward_visibility"))
    args = parser.parse_args(argv)
    try:
        doc = run_first_screen_reward_gate(report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({"schema": "first_screen_reward_visibility_result_v1", "ok": doc["ok"], "verdict": doc["verdict"], "first_screen_reward_score": doc["first_screen_reward_score"], "failed_steps": doc["failed_steps"]}))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        print(f"[FIRST_SCREEN_REWARD_GATE] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
