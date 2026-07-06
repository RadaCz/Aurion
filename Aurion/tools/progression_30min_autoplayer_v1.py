"""Aurion 30-minute progression autoplayer v1.

Purpose
-------
Run a deterministic, API-level long-session proof without waiting for real
wall-clock time. The tool simulates the shape of a 30-minute first play session
by advancing ticks through the existing tick runner and interacting with the
public Game API as a client.

It proves the current build supports more than a first scripted tutorial loop:
  - first build feedback,
  - tick progression,
  - build completion/progress evidence,
  - map travel/report feedback,
  - second build feedback,
  - resource/economy pressure evidence,
  - proof export.

Safety contract:
  - no daemon,
  - no external network,
  - no wall-clock truth,
  - no direct edits to Core/game source,
  - writes only workdir + reports artifacts.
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

_SCHEMA = "progression_30min_autoplayer_v1"
_VERDICT_PASS = "PROGRESSION_30MIN_PLAYABLE"
_VERDICT_UX = "PROGRESSION_30MIN_NEEDS_UX_FIX"
_VERDICT_FAIL = "PROGRESSION_30MIN_NOT_PLAYABLE"
_SEED = 1
_CONTRACT_PATH = ROOT / "game" / "contracts" / "game_contract_v0.json"
_STEP_POINTS = 10
_RESOURCE_KEYS = ("wood", "clay", "iron", "food")
_COMMAND_TOKENS = ("VILLAGE_BUILD_START", "TRAVEL_START", "MAP_ACTION", "SCOUT")

_STEP_MEANINGS: dict[str, str] = {
    "start_works": "A brand-new player can start the long-session proof.",
    "village_resources_visible": "The player sees the village economy before making decisions.",
    "first_build_feedback": "The first build produces readable player feedback.",
    "tick_progression_advances": "The world advances through ticks without real-time waiting.",
    "build_completion_evidence": "The first build has progress/completion evidence after ticks advance.",
    "map_travel_report": "The player can move/explore on the map and receive a report.",
    "second_build_feedback_dynamic": "A second build/upgrade uses contextual copy, not the first-script text.",
    "economy_pressure_evidence": "Resources, costs/progress, and deltas create an economic reason to choose next actions.",
    "followup_choice_exists": "After the second loop, the game still gives the player a next choice.",
    "export_proof_exists": "The session can be exported as proof/evidence.",
}


def percent(flags: Mapping[str, bool]) -> int:
    if not flags:
        return 0
    return int(round((sum(1 for value in flags.values() if bool(value)) / len(flags)) * 100))


def classify_progression_verdict(
    progression_score: int,
    economy_score: int,
    decision_score: int,
    copy_score: int,
    proof_score: int,
    failed_steps: Sequence[str],
) -> str:
    """Return a verdict from the full proof state, not just one score."""
    p = int(progression_score)
    e = int(economy_score)
    d = int(decision_score)
    c = int(copy_score)
    pr = int(proof_score)
    failed = [str(x) for x in failed_steps]
    if p >= 90 and e >= 80 and d >= 90 and c >= 90 and pr >= 90 and not failed:
        return _VERDICT_PASS
    if p >= 70 and c >= 70 and pr >= 70:
        return _VERDICT_UX
    return _VERDICT_FAIL


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    name_s = str(name)
    return {
        "name": name_s,
        "ok": bool(ok),
        "points": _STEP_POINTS if ok else 0,
        "detail": str(detail),
        "player_meaning": _STEP_MEANINGS.get(name_s, "Progression proof step."),
        "evidence": dict(evidence or {}),
    }


def _load_json(path: Path, fallback: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return fallback


def _load_events(workdir: Path) -> list[dict[str, Any]]:
    path = workdir / "events.jsonl"
    out: list[dict[str, Any]] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return out
    for line in lines:
        try:
            item = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def _event_types(events: Sequence[Mapping[str, Any]]) -> set[str]:
    return {str(ev.get("type") or "") for ev in events}


def _resources_from_tile(tile_body: Mapping[str, Any]) -> dict[str, int]:
    hint = tile_body.get("village_state_hint") if isinstance(tile_body.get("village_state_hint"), dict) else {}
    production = hint.get("production") if isinstance(hint.get("production"), dict) else {}
    current = production.get("current") if isinstance(production.get("current"), dict) else {}
    out: dict[str, int] = {}
    for key in _RESOURCE_KEYS:
        try:
            out[key] = int(current.get(key) or 0)
        except (TypeError, ValueError):
            out[key] = 0
    return out


def _buildings_from_tile(tile_body: Mapping[str, Any]) -> dict[str, int]:
    hint = tile_body.get("village_state_hint") if isinstance(tile_body.get("village_state_hint"), dict) else {}
    buildings = hint.get("buildings") if isinstance(hint.get("buildings"), dict) else {}
    out: dict[str, int] = {}
    for key, value in buildings.items():
        try:
            out[str(key)] = int(value or 0)
        except (TypeError, ValueError):
            out[str(key)] = 0
    return out


def _copy_is_player_facing(item: Mapping[str, Any]) -> bool:
    ok, _ = _has_human_fields(item)
    if not ok:
        return False
    summary = str(item.get("summary") or "")
    next_hint = str(item.get("next_hint") or "")
    joined = (summary + "\n" + next_hint).upper()
    if any(token in joined for token in _COMMAND_TOKENS):
        return False
    if summary.strip().lower().endswith(" submitted"):
        return False
    return True


def _resource_delta(before: Mapping[str, int], after: Mapping[str, int]) -> bool:
    for key in _RESOURCE_KEYS:
        if int(after.get(key) or 0) != int(before.get(key) or 0):
            return True
    return False


def _write_markdown(doc: Mapping[str, Any], path: Path) -> None:
    lines = [
        "# Aurion 30-minute Progression Autoplayer v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Progression score: `{doc.get('progression_score')}` / 100",
        f"Economy score: `{doc.get('economy_score')}` / 100",
        f"Decision score: `{doc.get('decision_score')}` / 100",
        f"Copy score: `{doc.get('copy_score')}` / 100",
        f"Proof score: `{doc.get('proof_score')}` / 100",
        "",
        "## Steps",
        "",
    ]
    for step in doc.get("steps", []):
        if not isinstance(step, dict):
            continue
        mark = "PASS" if step.get("ok") else "FAIL"
        lines.append(f"- `{mark}` **{step.get('name')}** — {step.get('detail')} (+{int(step.get('points') or 0)})")
        meaning = str(step.get("player_meaning") or "").strip()
        if meaning:
            lines.append(f"  - Player meaning: {meaning}")
    lines.extend(["", "## Score flags", ""])
    for block_name in ("economy_flags", "decision_flags", "copy_flags", "proof_flags"):
        flags = doc.get(block_name) if isinstance(doc.get(block_name), dict) else {}
        lines.append(f"### {block_name}")
        for key in sorted(flags):
            lines.append(f"- `{key}`: {'PASS' if bool(flags[key]) else 'FAIL'}")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_html(doc: Mapping[str, Any], path: Path) -> None:
    step_rows: list[str] = []
    for step in doc.get("steps", []):
        if not isinstance(step, dict):
            continue
        mark = "PASS" if step.get("ok") else "FAIL"
        step_rows.append(
            "<tr>"
            f"<td>{html.escape(str(step.get('name') or ''))}</td>"
            f"<td class='{mark.lower()}'>{mark}</td>"
            f"<td>{html.escape(str(step.get('detail') or ''))}</td>"
            f"<td>{html.escape(str(step.get('player_meaning') or ''))}</td>"
            f"<td>{int(step.get('points') or 0)}</td>"
            "</tr>"
        )
    flag_tables: list[str] = []
    for block_name in ("economy_flags", "decision_flags", "copy_flags", "proof_flags"):
        flags = doc.get(block_name) if isinstance(doc.get(block_name), dict) else {}
        rows = "".join(
            "<tr>" f"<td>{html.escape(str(key))}</td>" f"<td>{'PASS' if bool(flags[key]) else 'FAIL'}</td>" "</tr>"
            for key in sorted(flags)
        )
        flag_tables.append(f"<div class='card'><h2>{html.escape(block_name)}</h2><table><tbody>{rows}</tbody></table></div>")
    out = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" /><title>Aurion 30-minute Progression Evidence</title>
<style>body{{font-family:system-ui;margin:32px;background:#0f172a;color:#e5e7eb}}.card{{border:1px solid #334155;border-radius:16px;padding:18px;background:#111827;margin-bottom:18px}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #334155;padding:10px;text-align:left;vertical-align:top}}th{{color:#93c5fd}}.pass{{color:#86efac;font-weight:800}}.fail{{color:#fca5a5;font-weight:800}}code{{color:#fef3c7}}</style></head>
<body>
<h1>Aurion 30-minute Progression Evidence</h1>
<div class="card"><p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict') or ''))}</code></p><p><b>Progression:</b> <code>{int(doc.get('progression_score') or 0)} / 100</code></p><p><b>Economy:</b> <code>{int(doc.get('economy_score') or 0)} / 100</code></p><p><b>Decision:</b> <code>{int(doc.get('decision_score') or 0)} / 100</code></p><p><b>Copy:</b> <code>{int(doc.get('copy_score') or 0)} / 100</code></p><p><b>Proof:</b> <code>{int(doc.get('proof_score') or 0)} / 100</code></p></div>
<div class="card"><h2>Progression path</h2><table><thead><tr><th>Step</th><th>Result</th><th>Evidence</th><th>Player meaning</th><th>Points</th></tr></thead><tbody>{''.join(step_rows)}</tbody></table></div>
{''.join(flag_tables)}
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(out, encoding="utf-8")


def _write_regression_ledger(doc: Mapping[str, Any], report_dir: Path) -> None:
    if doc.get("ok") is True:
        return
    reg_dir = (report_dir / ".." / "regressions").resolve()
    reg_dir.mkdir(parents=True, exist_ok=True)
    failed = doc.get("failed_steps") if isinstance(doc.get("failed_steps"), list) else []
    lines = [
        "# 30-minute Progression Regression Ledger",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Progression score: `{doc.get('progression_score')}` / 100",
        f"Economy score: `{doc.get('economy_score')}` / 100",
        f"Decision score: `{doc.get('decision_score')}` / 100",
        f"Copy score: `{doc.get('copy_score')}` / 100",
        f"Proof score: `{doc.get('proof_score')}` / 100",
        "",
        "## Failed steps",
        "",
    ]
    if failed:
        for name in failed:
            severity = "P0" if str(name) in {"start_works", "first_build_feedback", "export_proof_exists"} else "P1"
            lines.append(f"- `{severity}` {name}")
    else:
        lines.append("- None")
    for block_name in ("economy_flags", "decision_flags", "copy_flags", "proof_flags"):
        flags = doc.get(block_name) if isinstance(doc.get(block_name), dict) else {}
        missing = [key for key in sorted(flags) if not bool(flags[key])]
        if missing:
            lines.extend(["", f"## {block_name}", ""])
            for key in missing:
                lines.append(f"- `P2` {key}: missing or false")
    (reg_dir / "progression_30min_regression_latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_progression_30min(*, workdir: Path, report_dir: Path) -> dict[str, Any]:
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
    feedback: dict[str, Any] = {}
    player_id = ""
    village_id = "v0"
    sx = 0
    sy = 0
    before_resources: dict[str, int] = {}
    after_tick_resources: dict[str, int] = {}
    first_buildings_after_ticks: dict[str, int] = {}
    second_summary = ""

    try:
        _probe_ready("127.0.0.1", port)
        beta = _http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={"client": "progression_30min_autoplayer_v1", "scan_radius": 4, "version": "v15"})
        beta_body = beta.body if isinstance(beta.body, dict) else {}
        player_id = str(beta_body.get("player_id") or "")
        village_id = str(beta_body.get("village_id") or "v0")
        spawn = beta_body.get("spawn") if isinstance(beta_body.get("spawn"), dict) else {}
        sx = int(spawn.get("x") or 0)
        sy = int(spawn.get("y") or 0)
        steps.append(_step("start_works", beta.status == 200 and bool(player_id), f"beta/start status={beta.status} player_id={player_id or 'missing'}", evidence={"village_id": village_id}))

        run_tick(str(workdir), str(_CONTRACT_PATH))
        tile0 = _http_json("127.0.0.1", port, "GET", f"/api/game/map/tile_explain?player_id={player_id}&x={sx}&y={sy}")
        tile0_body = tile0.body if isinstance(tile0.body, dict) else {}
        before_resources = _resources_from_tile(tile0_body)
        resources_visible = all(key in before_resources for key in _RESOURCE_KEYS) and any(before_resources.values())
        steps.append(_step("village_resources_visible", tile0.status == 200 and resources_visible, f"tile_explain status={tile0.status} resources={before_resources}"))

        build1 = _http_json("127.0.0.1", port, "POST", "/api/game/command", body={"player_id": player_id, "type": "VILLAGE_BUILD_START", "payload": {"village_id": village_id, "building": "farm"}, "client_request_id": "progression_build_farm_001"})
        lar1 = _http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={player_id}")
        lar1_body = lar1.body if isinstance(lar1.body, dict) else {}
        h1_ok, h1_detail = _has_human_fields(lar1_body)
        feedback["after_first_build"] = {"summary": lar1_body.get("summary"), "next_hint": lar1_body.get("next_hint"), "reason_code": lar1_body.get("reason_code")}
        steps.append(_step("first_build_feedback", build1.status == 200 and lar1.status == 200 and _copy_is_player_facing(lar1_body), f"build status={build1.status}; report={h1_detail}"))

        world_before = _load_json(workdir / "world.json", {})
        tick_before = int(world_before.get("tick") or 0) if isinstance(world_before, dict) else 0
        for _ in range(8):
            run_tick(str(workdir), str(_CONTRACT_PATH))
        world_after = _load_json(workdir / "world.json", {})
        tick_after = int(world_after.get("tick") or 0) if isinstance(world_after, dict) else 0
        steps.append(_step("tick_progression_advances", tick_after > tick_before, f"tick {tick_before}->{tick_after}", evidence={"ticks_advanced": tick_after - tick_before}))

        tile_after_ticks = _http_json("127.0.0.1", port, "GET", f"/api/game/map/tile_explain?player_id={player_id}&x={sx}&y={sy}")
        tile_after_body = tile_after_ticks.body if isinstance(tile_after_ticks.body, dict) else {}
        after_tick_resources = _resources_from_tile(tile_after_body)
        first_buildings_after_ticks = _buildings_from_tile(tile_after_body)
        events_after_build = _load_events(workdir)
        types_after_build = _event_types(events_after_build)
        build_finished = "BUILD_FINISHED" in types_after_build or int(first_buildings_after_ticks.get("farm") or 0) >= 1
        build_started = "BUILD_START" in types_after_build
        steps.append(_step("build_completion_evidence", build_started and build_finished, f"BUILD_START={build_started} BUILD_FINISHED/building_level={build_finished}", evidence={"farm_level": first_buildings_after_ticks.get("farm", 0)}))

        map_res = _http_json("127.0.0.1", port, "GET", f"/api/game/map?player_id={player_id}&cx={sx}&cy={sy}&radius=2")
        map_body = map_res.body if isinstance(map_res.body, dict) else {}
        tiles = map_body.get("tiles")
        adj = _http_json("127.0.0.1", port, "GET", f"/api/game/map/tile_explain?player_id={player_id}&x={sx + 1}&y={sy}")
        travel = _http_json("127.0.0.1", port, "POST", "/api/game/command", body={"player_id": player_id, "type": "TRAVEL_START", "payload": {"to_x": sx + 1, "to_y": sy}, "client_request_id": "progression_travel_001"})
        for _ in range(4):
            run_tick(str(workdir), str(_CONTRACT_PATH))
        lar2 = _http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={player_id}")
        lar2_body = lar2.body if isinstance(lar2.body, dict) else {}
        h2_ok, h2_detail = _has_human_fields(lar2_body)
        feedback["after_travel"] = {"summary": lar2_body.get("summary"), "next_hint": lar2_body.get("next_hint"), "reason_code": lar2_body.get("reason_code")}
        map_option = map_res.status == 200 and (isinstance(tiles, list) or "schema" in map_body) and adj.status == 200
        travel_events = _event_types(_load_events(workdir))
        travel_evidence = "TRAVEL_STARTED" in travel_events or "TRAVEL_ARRIVED" in travel_events
        steps.append(_step("map_travel_report", map_option and travel.status == 200 and travel_evidence and h2_ok and _copy_is_player_facing(lar2_body), f"map={map_res.status}; adjacent={adj.status}; travel={travel.status}; report={h2_detail}; travel_event={travel_evidence}"))

        build2 = _http_json("127.0.0.1", port, "POST", "/api/game/command", body={"player_id": player_id, "type": "VILLAGE_BUILD_START", "payload": {"village_id": village_id, "building": "warehouse"}, "client_request_id": "progression_build_warehouse_001"})
        lar3 = _http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={player_id}")
        lar3_body = lar3.body if isinstance(lar3.body, dict) else {}
        h3_ok, h3_detail = _has_human_fields(lar3_body)
        second_summary = str(lar3_body.get("summary") or "")
        feedback["after_second_build"] = {"summary": lar3_body.get("summary"), "next_hint": lar3_body.get("next_hint"), "reason_code": lar3_body.get("reason_code")}
        build2_body = build2.body if isinstance(build2.body, dict) else {}
        second_build_ok = build2.status == 200 and (build2_body.get("ok") is True or build2_body.get("status") == "ok")
        dynamic_second_copy = h3_ok and _copy_is_player_facing(lar3_body) and "Storage" in second_summary and "Farm" not in second_summary
        steps.append(_step("second_build_feedback_dynamic", second_build_ok and dynamic_second_copy, f"second build={build2.status}; report={h3_detail}; summary={second_summary!r}"))

        economy_ok = resources_visible and _resource_delta(before_resources, after_tick_resources) and build_started and build_finished and second_build_ok
        steps.append(_step("economy_pressure_evidence", economy_ok, "resources + resource delta + build progress/completion + second build accepted", evidence={"before": before_resources, "after_ticks": after_tick_resources}))

        next_hints = [str(lar1_body.get("next_hint") or "").strip(), str(lar2_body.get("next_hint") or "").strip(), str(lar3_body.get("next_hint") or "").strip()]
        followup_choice = bool(next_hints[1]) and bool(next_hints[2]) and map_option and second_build_ok
        steps.append(_step("followup_choice_exists", followup_choice, "next hints after travel and second build are present" if followup_choice else "follow-up choice missing"))

        export = _http_json("127.0.0.1", port, "GET", "/api/game/export?stage=MVP_READY")
        export_body = export.body if isinstance(export.body, dict) else {}
        export_schema = str(export_body.get("schema") or export_body.get("error") or "")
        steps.append(_step("export_proof_exists", export.status in (200, 409) and bool(export_schema), f"export status={export.status} schema={export_schema or 'missing'}"))
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2.0)

    failed = [str(s.get("name")) for s in steps if not s.get("ok")]
    progression_score = sum(int(s.get("points") or 0) for s in steps)
    event_types = _event_types(_load_events(workdir))
    economy_flags = {
        "resource_state_exists": bool(before_resources) and all(key in before_resources for key in _RESOURCE_KEYS),
        "resource_delta_after_ticks": _resource_delta(before_resources, after_tick_resources),
        "build_start_seen": "BUILD_START" in event_types,
        "build_completion_seen": "BUILD_FINISHED" in event_types or int(first_buildings_after_ticks.get("farm") or 0) >= 1,
        "second_build_accepted": any(step.get("name") == "second_build_feedback_dynamic" and step.get("ok") for step in steps),
    }
    decision_flags = {
        "next_hint_after_first_build": bool(str(feedback.get("after_first_build", {}).get("next_hint") if isinstance(feedback.get("after_first_build"), dict) else "").strip()),
        "map_option_exists": any(step.get("name") == "map_travel_report" and step.get("ok") for step in steps),
        "next_hint_after_travel": bool(str(feedback.get("after_travel", {}).get("next_hint") if isinstance(feedback.get("after_travel"), dict) else "").strip()),
        "next_hint_after_second_build": bool(str(feedback.get("after_second_build", {}).get("next_hint") if isinstance(feedback.get("after_second_build"), dict) else "").strip()),
    }
    copy_flags = {
        "first_build_copy_player_facing": any(step.get("name") == "first_build_feedback" and step.get("ok") for step in steps),
        "travel_copy_player_facing": any(step.get("name") == "map_travel_report" and step.get("ok") for step in steps),
        "second_build_copy_contextual": any(step.get("name") == "second_build_feedback_dynamic" and step.get("ok") for step in steps),
        "raw_command_tokens_absent": not any(token in canonical_dumps(feedback).upper() for token in _COMMAND_TOKENS),
    }
    proof_flags = {
        "export_schema_present": any(step.get("name") == "export_proof_exists" and step.get("ok") for step in steps),
        "event_log_present": bool(event_types),
    }
    economy_score = percent(economy_flags)
    decision_score = percent(decision_flags)
    copy_score = percent(copy_flags)
    proof_score = percent(proof_flags)
    verdict = classify_progression_verdict(progression_score, economy_score, decision_score, copy_score, proof_score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _VERDICT_PASS,
        "verdict": verdict,
        "progression_score": progression_score,
        "economy_score": economy_score,
        "decision_score": decision_score,
        "copy_score": copy_score,
        "proof_score": proof_score,
        "max_score": 100,
        "player_id": player_id,
        "village_id": village_id,
        "spawn": {"x": sx, "y": sy},
        "steps": steps,
        "failed_steps": failed,
        "command_feedback": feedback,
        "economy_flags": economy_flags,
        "decision_flags": decision_flags,
        "copy_flags": copy_flags,
        "proof_flags": proof_flags,
        "determinism": {"seed": _SEED, "tick_advancement": "direct deterministic run_tick", "wall_clock_used_for_truth": False, "network": "local in-process HTTP only", "direct_core_state_mutation": False},
    }
    (report_dir / "progression_30min_report.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    _write_markdown(doc, report_dir / "progression_30min_report.md")
    _write_html(doc, report_dir / "progression_30min_report.html")
    _write_regression_ledger(doc, report_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion 30-minute Progression Autoplayer v1")
    parser.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "progression_30min_autoplayer_v1"))
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "progression_30min_autoplay"))
    args = parser.parse_args(argv)
    try:
        doc = run_progression_30min(workdir=Path(str(args.workdir)), report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "progression_30min_autoplayer_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "progression_score": doc["progression_score"],
            "economy_score": doc["economy_score"],
            "decision_score": doc["decision_score"],
            "copy_score": doc["copy_score"],
            "proof_score": doc["proof_score"],
            "failed_steps": doc["failed_steps"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[PROGRESSION_30MIN_AUTOPLAYER] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
