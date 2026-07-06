"""Aurion Second Loop Autoplayer v1.

Purpose
-------
Run a deterministic, API-level player simulation beyond the first scripted
session. This proves that the player can complete the first loop and still get
a second meaningful action, readable feedback, a map option, report evidence,
and an export proof.

It is a client-side operator tool:
  - no direct Core state mutation,
  - no daemon,
  - no external network,
  - no wall-clock truth,
  - writes only reports/workdir artifacts.
"""

from __future__ import annotations

import argparse
import html
import http.client
import json
import shutil
import sys
import threading
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from clients.game_api.service import _ServerConfig, create_server
from game.mvp.tick_runner import init_workdir, run_tick
from tools.first_session_autoplayer_v1 import _has_human_fields, _http_json, _probe_ready

_SCHEMA = "second_loop_autoplayer_v1"
_VERDICT_PASS = "SECOND_LOOP_PLAYABLE"
_VERDICT_UX = "SECOND_LOOP_NEEDS_UX_FIX"
_VERDICT_FAIL = "SECOND_LOOP_NOT_PLAYABLE_YET"
_SEED = 1
_CONTRACT_PATH = ROOT / "game" / "contracts" / "game_contract_v0.json"
_STEP_POINTS = 10

_STEP_MEANINGS: dict[str, str] = {
    "start_works": "A brand-new player can start a second-loop proof run.",
    "village_and_resources_visible": "The village/economy surface remains visible after bootstrap.",
    "first_build_feedback": "The first build action produces readable player feedback.",
    "map_travel_feedback": "The map step produces readable travel/report feedback.",
    "followup_next_hint_visible": "After the first report, the game still recommends a next action.",
    "second_build_command_works": "The player can submit a second village action instead of ending at tutorial step one.",
    "second_build_feedback_dynamic": "The second build feedback is contextual and not hardcoded to Farm.",
    "decision_has_next_action": "The player sees a next action signal after the first loop.",
    "decision_has_map_option": "The player has a map option/adjacent tile to continue exploring.",
    "export_proof_exists": "The run can produce proof/evidence for the resulting state.",
}


def classify_score(score: int) -> str:
    score = int(score)
    if score >= 90:
        return _VERDICT_PASS
    if score >= 70:
        return _VERDICT_UX
    return _VERDICT_FAIL


def classify_second_loop_verdict(score: int, decision: int, failed_steps: Sequence[str]) -> str:
    """Return a verdict from the full second-loop state.

    v14 used only score. v15 also considers decision_score and failed_steps so
    reports cannot say SECOND_LOOP_PLAYABLE while ok=False.
    """
    score_i = int(score)
    decision_i = int(decision)
    failed = [str(x) for x in failed_steps]
    if score_i >= 90 and decision_i >= 90 and not failed:
        return _VERDICT_PASS
    if score_i >= 70:
        return _VERDICT_UX
    return _VERDICT_FAIL


def _resource_delta(before: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    for key in ("wood", "clay", "iron", "food"):
        try:
            if int(after.get(key) or 0) != int(before.get(key) or 0):
                return True
        except (TypeError, ValueError):
            continue
    return False


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    name_s = str(name)
    return {
        "name": name_s,
        "ok": bool(ok),
        "points": _STEP_POINTS if ok else 0,
        "detail": str(detail),
        "player_meaning": _STEP_MEANINGS.get(name_s, "Second-loop player contract step."),
        "evidence": dict(evidence or {}),
    }


def decision_score(flags: Mapping[str, bool]) -> int:
    if not flags:
        return 0
    total = len(flags)
    passed = sum(1 for value in flags.values() if bool(value))
    return int(round((passed / total) * 100))


def _write_md(doc: Mapping[str, Any], path: Path) -> None:
    lines = [
        "# Aurion Second Loop Autoplayer v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('second_loop_score')}` / 100",
        f"Decision score: `{doc.get('decision_score')}` / 100",
        f"Player: `{doc.get('player_id') or ''}`",
        "",
        "## Steps",
        "",
    ]
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            mark = "PASS" if step.get("ok") else "FAIL"
            lines.append(f"- `{mark}` **{step.get('name')}** — {step.get('detail')} (+{int(step.get('points') or 0)})")
            if step.get("player_meaning"):
                lines.append(f"  - Player meaning: {step.get('player_meaning')}")
    lines.extend(["", "## Decision flags", ""])
    flags = doc.get("decision_flags") if isinstance(doc.get("decision_flags"), dict) else {}
    for key in sorted(flags):
        lines.append(f"- `{key}`: `{bool(flags[key])}`")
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
    flags = doc.get("decision_flags") if isinstance(doc.get("decision_flags"), dict) else {}
    flag_rows = "".join(
        "<tr>" f"<td>{html.escape(str(k))}</td>" f"<td>{'PASS' if bool(flags[k]) else 'FAIL'}</td>" "</tr>"
        for k in sorted(flags)
    )
    out = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" /><title>Aurion Second Loop Evidence</title>
<style>body{{font-family:system-ui;margin:32px;background:#0f172a;color:#e5e7eb}}.card{{border:1px solid #334155;border-radius:16px;padding:18px;background:#111827;margin-bottom:18px}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #334155;padding:10px;text-align:left;vertical-align:top}}th{{color:#93c5fd}}.pass{{color:#86efac;font-weight:800}}.fail{{color:#fca5a5;font-weight:800}}code{{color:#fef3c7}}</style></head>
<body>
<h1>Aurion Second Loop Evidence</h1>
<div class="card"><p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict') or ''))}</code></p><p><b>Score:</b> <code>{int(doc.get('second_loop_score') or 0)} / 100</code></p><p><b>Decision score:</b> <code>{int(doc.get('decision_score') or 0)} / 100</code></p></div>
<div class="card"><h2>Second-loop path</h2><table><thead><tr><th>Step</th><th>Result</th><th>Evidence</th><th>Player meaning</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<div class="card"><h2>Decision flags</h2><table><thead><tr><th>Flag</th><th>Result</th></tr></thead><tbody>{flag_rows}</tbody></table></div>
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(out, encoding="utf-8")


def _write_regression_ledger(doc: Mapping[str, Any], report_dir: Path) -> None:
    score = int(doc.get("second_loop_score") or 0)
    decision = int(doc.get("decision_score") or 0)
    failed = doc.get("failed_steps") if isinstance(doc.get("failed_steps"), list) else []
    if score >= 90 and decision >= 90 and not failed:
        return
    reg_dir = (report_dir / ".." / "regressions").resolve()
    reg_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Second Loop Regression Ledger",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{score}` / 100",
        f"Decision score: `{decision}` / 100",
        "",
        "## Failed steps",
        "",
    ]
    if failed:
        for name in failed:
            severity = "P0" if str(name) in {"start_works", "first_build_feedback"} else "P1"
            lines.append(f"- `{severity}` {name}")
    else:
        lines.append("- None")
    lines.extend(["", "## Decision flags", ""])
    flags = doc.get("decision_flags") if isinstance(doc.get("decision_flags"), dict) else {}
    for key in sorted(flags):
        if not bool(flags[key]):
            lines.append(f"- `P2` {key}: missing or false")
    (reg_dir / "second_loop_regression_latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_second_loop(*, workdir: Path, report_dir: Path) -> dict[str, Any]:
    workdir = guard_repo_write(Path(workdir).resolve())
    report_dir = guard_repo_write(Path(report_dir).resolve())
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    init_workdir(str(workdir), seed=_SEED, season_length_ticks=1000)
    cfg = _ServerConfig(workdir=str(workdir), web_root=None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    steps: list[dict[str, Any]] = []
    player_id = ""
    village_id = "v0"
    sx = 0
    sy = 0
    feedback: dict[str, Any] = {}
    decision_flags: dict[str, bool] = {}

    try:
        _probe_ready("127.0.0.1", port)
        beta = _http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={"client": "second_loop_autoplayer_v1", "scan_radius": 4, "version": "v14"})
        beta_body = beta.body if isinstance(beta.body, dict) else {}
        player_id = str(beta_body.get("player_id") or "")
        village_id = str(beta_body.get("village_id") or "v0")
        spawn = beta_body.get("spawn") if isinstance(beta_body.get("spawn"), dict) else {}
        sx = int(spawn.get("x") or 0)
        sy = int(spawn.get("y") or 0)
        steps.append(_step("start_works", beta.status == 200 and bool(player_id), f"beta/start status={beta.status} player_id={player_id or 'missing'}", evidence={"village_id": village_id}))

        run_tick(str(workdir), str(_CONTRACT_PATH))
        tile = _http_json("127.0.0.1", port, "GET", f"/api/game/map/tile_explain?player_id={player_id}&x={sx}&y={sy}")
        tile_body = tile.body if isinstance(tile.body, dict) else {}
        hint = tile_body.get("village_state_hint") if isinstance(tile_body.get("village_state_hint"), dict) else {}
        production = hint.get("production") if isinstance(hint.get("production"), dict) else {}
        current = production.get("current") if isinstance(production.get("current"), dict) else {}
        panel = hint.get("village_panel") if isinstance(hint.get("village_panel"), dict) else {}
        suggested = panel.get("suggested_action") if isinstance(panel.get("suggested_action"), dict) else {}
        resources_visible = all(k in current for k in ("wood", "clay", "iron", "food"))
        initial_resources = dict(current)
        village_ok = tile.status == 200 and resources_visible and bool(suggested)
        steps.append(_step("village_and_resources_visible", village_ok, f"tile_explain status={tile.status} resources={sorted(current)} suggested={bool(suggested)}"))

        build1 = _http_json("127.0.0.1", port, "POST", "/api/game/command", body={"player_id": player_id, "type": "VILLAGE_BUILD_START", "payload": {"village_id": village_id, "building": "farm"}, "client_request_id": "second_loop_build_farm_001"})
        lar1 = _http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={player_id}")
        lar1_body = lar1.body if isinstance(lar1.body, dict) else {}
        h1_ok, h1_detail = _has_human_fields(lar1_body)
        feedback["after_first_build"] = {"summary": lar1_body.get("summary"), "next_hint": lar1_body.get("next_hint"), "reason_code": lar1_body.get("reason_code")}
        steps.append(_step("first_build_feedback", build1.status == 200 and lar1.status == 200 and h1_ok, f"build status={build1.status}; report={h1_detail}"))
        tile_after_first = _http_json("127.0.0.1", port, "GET", f"/api/game/map/tile_explain?player_id={player_id}&x={sx}&y={sy}")
        tile_after_first_body = tile_after_first.body if isinstance(tile_after_first.body, dict) else {}
        hint_after_first = tile_after_first_body.get("village_state_hint") if isinstance(tile_after_first_body.get("village_state_hint"), dict) else {}
        production_after_first = hint_after_first.get("production") if isinstance(hint_after_first.get("production"), dict) else {}
        current_after_first = production_after_first.get("current") if isinstance(production_after_first.get("current"), dict) else {}

        map_res = _http_json("127.0.0.1", port, "GET", f"/api/game/map?player_id={player_id}&cx={sx}&cy={sy}&radius=2")
        map_body = map_res.body if isinstance(map_res.body, dict) else {}
        tiles = map_body.get("tiles")
        adj = _http_json("127.0.0.1", port, "GET", f"/api/game/map/tile_explain?player_id={player_id}&x={sx + 1}&y={sy}")
        travel = _http_json("127.0.0.1", port, "POST", "/api/game/command", body={"player_id": player_id, "type": "TRAVEL_START", "payload": {"to_x": sx + 1, "to_y": sy}, "client_request_id": "second_loop_travel_001"})
        lar2 = _http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={player_id}")
        lar2_body = lar2.body if isinstance(lar2.body, dict) else {}
        h2_ok, h2_detail = _has_human_fields(lar2_body)
        feedback["after_travel"] = {"summary": lar2_body.get("summary"), "next_hint": lar2_body.get("next_hint"), "reason_code": lar2_body.get("reason_code")}
        map_option = map_res.status == 200 and (isinstance(tiles, list) or "schema" in map_body) and adj.status == 200
        steps.append(_step("map_travel_feedback", map_option and travel.status == 200 and lar2.status == 200 and h2_ok, f"map={map_res.status}; adjacent={adj.status}; travel={travel.status}; report={h2_detail}"))

        followup_hint = str(lar2_body.get("next_hint") or "").strip()
        steps.append(_step("followup_next_hint_visible", bool(followup_hint), "next_hint present after map/travel report" if followup_hint else "next_hint missing after map/travel report"))

        build2 = _http_json("127.0.0.1", port, "POST", "/api/game/command", body={"player_id": player_id, "type": "VILLAGE_BUILD_START", "payload": {"village_id": village_id, "building": "warehouse"}, "client_request_id": "second_loop_build_warehouse_001"})
        build2_body = build2.body if isinstance(build2.body, dict) else {}
        second_build_ok = build2.status == 200 and (build2_body.get("ok") is True or build2_body.get("status") == "ok")
        steps.append(_step("second_build_command_works", second_build_ok, f"warehouse build status={build2.status} status_text={build2_body.get('status')}"))

        lar3 = _http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={player_id}")
        lar3_body = lar3.body if isinstance(lar3.body, dict) else {}
        h3_ok, h3_detail = _has_human_fields(lar3_body)
        summary3 = str(lar3_body.get("summary") or "")
        dynamic_copy_ok = h3_ok and "Storage" in summary3 and "Farm" not in summary3 and "VILLAGE_BUILD_START" not in summary3.upper()
        feedback["after_second_build"] = {"summary": lar3_body.get("summary"), "next_hint": lar3_body.get("next_hint"), "reason_code": lar3_body.get("reason_code")}
        steps.append(_step("second_build_feedback_dynamic", dynamic_copy_ok, f"second build report={h3_detail}; summary={summary3!r}"))

        decision_flags = {
            "has_next_action": bool(suggested) and bool(followup_hint),
            "has_reason": "reason_code" in lar1_body and "reason_code" in lar2_body and "reason_code" in lar3_body,
            "has_resource_pressure": resources_visible and bool(initial_resources) and build1.status == 200,
            "has_map_option": bool(map_option),
            "has_report_result": h1_ok and h2_ok and h3_ok,
            "has_followup_choice": second_build_ok and bool(str(lar3_body.get("next_hint") or "").strip()),
        }
        steps.append(_step("decision_has_next_action", decision_flags["has_next_action"], f"next_action={decision_flags['has_next_action']}"))
        steps.append(_step("decision_has_map_option", decision_flags["has_map_option"], f"map_option={decision_flags['has_map_option']}"))

        export = _http_json("127.0.0.1", port, "GET", "/api/game/export?stage=MVP_READY")
        export_body = export.body if isinstance(export.body, dict) else {}
        export_schema = str(export_body.get("schema") or export_body.get("error") or "")
        steps.append(_step("export_proof_exists", export.status in (200, 409) and bool(export_schema), f"export status={export.status} schema={export_schema or 'missing'}"))
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2.0)

    score = sum(int(s.get("points") or 0) for s in steps)
    dscore = decision_score(decision_flags)
    failed = [str(s.get("name")) for s in steps if not s.get("ok")]
    verdict = classify_second_loop_verdict(score, dscore, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _VERDICT_PASS,
        "verdict": verdict,
        "second_loop_score": score,
        "decision_score": dscore,
        "max_score": 100,
        "player_id": player_id,
        "village_id": village_id,
        "spawn": {"x": sx, "y": sy},
        "steps": steps,
        "failed_steps": failed,
        "command_feedback": feedback,
        "decision_flags": decision_flags,
        "determinism": {"seed": _SEED, "wall_clock_used_for_truth": False, "network": "local in-process HTTP only", "direct_core_state_mutation": False},
    }
    (report_dir / "second_loop_report.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    _write_md(doc, report_dir / "second_loop_report.md")
    _write_html(doc, report_dir / "second_loop_report.html")
    _write_regression_ledger(doc, report_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion Second Loop Autoplayer v1")
    parser.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "second_loop_autoplayer_v1"))
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "second_loop_autoplay"))
    args = parser.parse_args(argv)
    try:
        doc = run_second_loop(workdir=Path(str(args.workdir)), report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({"schema": "second_loop_autoplayer_result_v1", "ok": doc["ok"], "verdict": doc["verdict"], "second_loop_score": doc["second_loop_score"], "decision_score": doc["decision_score"], "failed_steps": doc["failed_steps"]}))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[SECOND_LOOP_AUTOPLAYER] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
