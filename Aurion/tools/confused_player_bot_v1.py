"""Aurion Confused Player Bot v1.

This is a deterministic browserless UI friction gate for a new player who has
no project context. It scans the local public game UI and asks a narrow product
question: can a confused player continue from the first screen without reading
API/debug language?

It does not mutate game state, call Core, or claim that the game is fun. It is
an evidence-producing ops tool between synthetic UI checks and human playtest.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.play_client_bundle_v1 import claim_reward_in_bundle, read_canonical_play_client

_SCHEMA = "confused_player_bot_v1"
_READY = "CONFUSED_PLAYER_CAN_CONTINUE"
_LOST = "CONFUSED_PLAYER_LOST"
_WEAK = "CONFUSED_PLAYER_NEEDS_P1_POLISH"

INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
PLAY_HTML = ROOT / "aurion_web" / "play.html"
UI_CORE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
UI_REPORTS = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js"
UI_MAP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"

_DEV_TOKENS = ("RESET WORLD", "AUTO 60s", "START 60s PLAYTEST", "EXPORT SEASON", "SUPPORT BUNDLE", "SMOKE (status")
_RAW_TOKENS = ("VILLAGE_BUILD_START", "TRAVEL_START", "COMMAND_REJECTED", "payload_b64", "traceback", "internal server error")
_STEP_POINTS: dict[str, int] = {
    "obvious_first_click": 14,
    "first_click_is_player_language": 12,
    "developer_tools_not_primary": 12,
    "first_plan_visible": 12,
    "reward_surface_visible": 10,
    "next_goal_surface_visible": 10,
    "report_proof_path_visible": 10,
    "map_or_village_surface_visible": 8,
    "primary_surface_not_raw_api": 8,
    "human_playtest_handoff_exists": 4,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required UI file missing: {path}")
    return path.read_text(encoding="utf-8")


def _between(text: str, start: str, end: str) -> str:
    s = text.find(start)
    if s < 0:
        return ""
    e = text.find(end, s)
    if e < 0:
        return text[s:]
    return text[s:e]


def _primary_surface(index_html: str) -> str:
    block = _between(index_html, '<div id="betaRootActions"', '<div id="travianRoot"')
    if block:
        return block
    block = _between(index_html, '<section class="quick">', '<div id="betaOpenModal"')
    return block or index_html[:20000]


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_confused_player(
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
            return _LOST
        if not failed:
            return _READY
    blockers = {"obvious_first_click", "developer_tools_not_primary", "primary_surface_not_raw_api"}
    if int(score) >= 90 and not failed:
        return _READY
    if failed & blockers or int(score) < 70:
        return _LOST
    return _WEAK


def _suggested_fix(name: str) -> str:
    fixes = {
        "obvious_first_click": "Keep #btnStartGuest visible and above the developer/debug surface.",
        "first_click_is_player_language": "Use a human label such as Založit vesnici, not a raw API action name.",
        "developer_tools_not_primary": "Keep reset/smoke/export controls folded behind Developer tools.",
        "first_plan_visible": "Show a compact first-ten-minutes route before any debug surface.",
        "reward_surface_visible": "Show #playerFirstRewardPanel after the first successful player action.",
        "next_goal_surface_visible": "Keep #nextStepPanel or next_hint rendering visible after actions.",
        "report_proof_path_visible": "Expose reports/proof/replay as player-facing evidence, not hidden ops data.",
        "map_or_village_surface_visible": "Keep Map/Village navigation visible from the first session surface.",
        "primary_surface_not_raw_api": "Remove raw command tokens and traceback/API wording from the primary player surface.",
        "human_playtest_handoff_exists": "Keep the manual playtest packet/backlog path ready for real human notes.",
    }
    return fixes.get(str(name), "Add a focused clarity fix for this confused-player surface.")


def _play_html_steps() -> list[dict[str, Any]]:
    if not PLAY_HTML.is_file():
        return []
    bundle = read_canonical_play_client()
    # UI diet (2026-07-26 slices) consolidated the dedicated first-session panels (#flowboard,
    # #first10MinPlan, #playerFirstRewardPanel, #nextStepPanel — all removed) into the always-on
    # taskmaster dock (server flow CTA + current_goal), the victory moment (reward), and the quest
    # rail (progression). These assertions follow the guidance to those surfaces (verified live: the
    # taskmaster CTA + current_goal render for a fresh guest; the victory card shows the reward).
    return [
        _step("play_html_flowboard_cta", "taskmasterDock" in bundle and "doFlowAction" in bundle and "current_goal" in bundle,
              "Canonical play client exposes the server-driven flow CTA (taskmaster dock)."),
        _step("play_html_auto_start", "/api/game/beta/start" in bundle and "Developer tools" not in bundle,
              "Canonical client auto-starts without developer-tool dominance."),
        _step("play_html_first_plan", "quest_rail" in bundle and "current_goal" in bundle,
              "Canonical client shows progressive guidance (quest rail sequence + current goal)."),
        _step("play_html_reward_surface", 'id="victoryMoment"' in bundle and claim_reward_in_bundle(bundle),
              "Canonical client surfaces the reward moment (victory card + claim-reward CTA)."),
        _step("play_html_next_step", "current_goal" in bundle and "next_hint" in bundle,
              "Canonical client renders the next-step hint (taskmaster current goal + next_hint)."),
        _step("play_html_claim_button", claim_reward_in_bundle(bundle),
              "Canonical flow board can surface claim-reward as secondary CTA."),
    ]


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for step in steps:
        if bool(step.get("ok")):
            continue
        name = str(step.get("name") or "unknown")
        severity = "P0" if name in {"obvious_first_click", "developer_tools_not_primary", "primary_surface_not_raw_api"} else "P1"
        out.append({
            "severity": severity,
            "surface": "confused_player_first_screen",
            "summary": f"Confused player friction: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "confused_player_bot_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    lines = ["# Aurion Confused Player Bot v1", "", f"Verdict: `{doc.get('verdict')}`", f"Score: `{doc.get('confused_player_score')}` / 100", "", "## Steps", ""]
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
    (report_dir / "confused_player_bot_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    rows = []
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            cls = "ok" if step.get("ok") else "bad"
            rows.append("<tr>" + f"<td class='{cls}'>{html.escape('PASS' if step.get('ok') else 'FAIL')}</td>" + f"<td>{html.escape(str(step.get('name') or ''))}</td>" + f"<td>{html.escape(str(step.get('detail') or ''))}</td>" + f"<td>{int(step.get('points') or 0)}</td>" + "</tr>")
    html_doc = f"""<!doctype html><html><head><meta charset='utf-8'><title>Aurion Confused Player Bot</title><style>body{{font-family:system-ui;background:#101827;color:#edf2ff;margin:32px}}.ok{{color:#8df0ad}}.bad{{color:#ff9a9a}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}}</style></head><body><h1>Aurion Confused Player Bot v1</h1><p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p><p><b>Score:</b> <code>{int(doc.get('confused_player_score') or 0)}/100</code></p><table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table></body></html>"""
    (report_dir / "confused_player_bot_v1.html").write_text(html_doc, encoding="utf-8")


def run_confused_player(*, report_dir: Path) -> dict[str, Any]:
    index = _read(INDEX)
    ui_core = _read(UI_CORE)
    ui_reports = _read(UI_REPORTS)
    ui_map = _read(UI_MAP)
    primary = _primary_surface(index)
    before_dev = primary.split("Developer tools", 1)[0]
    all_text = "\n".join((index, ui_core, ui_reports, ui_map))
    lower_all = all_text.lower()
    dev_leaks = [token for token in _DEV_TOKENS if token in before_dev]
    raw_leaks = [token for token in _RAW_TOKENS if token.lower() in before_dev.lower()]
    steps = _play_html_steps() + [
        _step("obvious_first_click", 'id="btnStartGuest"' in index and "Založit vesnici" in primary, "The first player CTA is visible and understandable."),
        _step("first_click_is_player_language", "Založit vesnici" in primary and "POST /" not in before_dev, "The first click is framed as a player action, not an endpoint."),
        _step("developer_tools_not_primary", not dev_leaks and "Developer tools" in primary, "Developer tools are folded away from the first surface.", evidence={"dev_leaks": dev_leaks}),
        _step("first_plan_visible", 'id="first10MinPlan"' in index and all(x in index for x in ("Vesnice", "Farma", "Mapa")), "The player sees a short first-session plan."),
        _step("reward_surface_visible", 'id="playerFirstRewardPanel"' in index and "betaPlayerSetReward" in ui_core, "A reward panel and reward helper exist for the first successful action."),
        _step("next_goal_surface_visible", 'id="nextStepPanel"' in index or "next_hint" in ui_reports, "The UI has a surface for the next goal."),
        _step("report_proof_path_visible", all(word in lower_all for word in ("report", "proof", "replay")), "Report/proof/replay path is visible in player UI assets."),
        _step("map_or_village_surface_visible", any(word in lower_all for word in ("map", "village", "vesnice", "tile")), "Map/Village continuation is present."),
        _step("primary_surface_not_raw_api", not raw_leaks, "The primary surface does not leak raw command/debug language.", evidence={"raw_leaks": raw_leaks}),
        _step("human_playtest_handoff_exists", (ROOT / "tools" / "human_playtest_triage_v1.py").is_file() and (ROOT / "tools" / "human_playtest_backlog_v1.py").is_file(), "Human playtest triage/backlog handoff exists."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step["name"]) for step in steps if not bool(step.get("ok"))]
    verdict = classify_confused_player(score, failed)
    frictions = _friction_points(steps)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _READY,
        "verdict": verdict,
        "confused_player_score": score,
        "max_score": 100,
        "ready_for_human_playtest": verdict == _READY,
        "failed_steps": failed,
        "friction_points": frictions,
        "steps": steps,
        "guardrails": [
            "This bot cannot prove fun.",
            "This bot only measures whether a new player can continue from the first UI surface.",
            "Human playtest remains the next truth layer.",
        ],
        "determinism": {"network": "none", "random": False, "wall_clock_used_for_truth": False, "direct_core_state_mutation": False},
    }
    out_dir = guard_repo_write(Path(report_dir).resolve())
    _write_reports(doc, out_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion Confused Player Bot v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "confused_player_bot"))
    args = parser.parse_args(argv)
    try:
        doc = run_confused_player(report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({"schema": "confused_player_bot_result_v1", "ok": doc["ok"], "verdict": doc["verdict"], "confused_player_score": doc["confused_player_score"], "failed_steps": doc["failed_steps"]}))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        print(f"[CONFUSED_PLAYER_BOT] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
