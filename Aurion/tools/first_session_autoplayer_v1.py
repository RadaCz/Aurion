"""Aurion First Session Autoplayer v1.

Purpose
-------
Run a deterministic, API-level simulation of a brand-new player session and
score whether the current build behaves like a playable first session instead
of a loose API dump.

The autoplayer is a client. It does not mutate Core files, does not patch game
state directly, and does not use network outside the local in-process HTTP
server created from clients.game_api.service.

Journey:
  POST /api/game/beta/start
  GET  /api/game/profile
  GET  /api/game/map/tile_explain
  POST /api/game/command      VILLAGE_BUILD_START
  GET  /api/game/last_action_report
  GET  /api/game/map
  GET  /api/game/map/tile_explain adjacent
  POST /api/game/command      TRAVEL_START
  GET  /api/game/last_action_report
  GET  /api/game/export

Verdicts:
  90-100 FIRST_SESSION_PLAYABLE
  70-89  FIRST_SESSION_NEEDS_UX_FIX
  0-69   NOT_PLAYABLE_YET

Determinism:
  deterministic under the supplied workdir seed and repository inputs.
  The report contains no wall-clock timestamp and no random data.

V12 adds a player-readable HTML evidence report and a regression ledger for
first-session score drops.

V13 promotes first-session copy warnings into a hard automation signal: the
player-facing summary and next_hint must not expose raw command identifiers or
generic "submitted" text.
"""

from __future__ import annotations

import argparse
import html
import http.client
import json
import shutil
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from clients.game_api.service import _ServerConfig, create_server
from game.mvp.tick_runner import init_workdir, run_tick

_SCHEMA = "first_session_autoplayer_v1"
_SEED = 1
_SCORE_STEP_POINTS = 10
_HUMAN_FIELDS = ("summary", "next_hint", "reason_code", "state_delta")
_CONTRACT_PATH = ROOT / "game" / "contracts" / "game_contract_v0.json"

_STEP_MEANINGS: dict[str, str] = {
    "start_works": "A new player can start without operator help.",
    "village_visible": "The player has a visible village/account surface.",
    "resources_visible": "The player sees the basic economy immediately.",
    "next_action_visible": "The game recommends a concrete next action.",
    "build_command_works": "The first village action can be executed through the public API.",
    "visible_feedback_after_build": "The player receives readable feedback after building.",
    "map_loads": "The world map is available after the village step.",
    "map_action_works": "The player can do a map/travel action after opening the map.",
    "feedback_report_exists": "The player receives readable feedback after the map action.",
    "next_action_after_report_exists": "The game tells the player what to do after the report/proof step.",
}

_COMMAND_TOKENS: tuple[str, ...] = (
    "VILLAGE_BUILD_START",
    "TRAVEL_START",
    "MAP_ACTION",
    "SCOUT",
)


@dataclass(frozen=True)
class HttpResult:
    status: int
    body: Any


def classify_score(score: int) -> str:
    """Classify the first-session score into a deterministic verdict."""
    score = int(score)
    if score >= 90:
        return "FIRST_SESSION_PLAYABLE"
    if score >= 70:
        return "FIRST_SESSION_NEEDS_UX_FIX"
    return "NOT_PLAYABLE_YET"


def _http_json(
    host: str,
    port: int,
    method: str,
    path: str,
    *,
    body: Optional[Mapping[str, Any]] = None,
) -> HttpResult:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if body is not None:
        data = canonical_dumps(dict(body)).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(host, int(port), timeout=15)
    try:
        conn.request(str(method).upper(), path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        try:
            obj = json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            obj = {"raw": raw.decode("utf-8", errors="replace")}
        return HttpResult(int(resp.status), obj)
    finally:
        conn.close()


def _probe_ready(host: str, port: int) -> None:
    last: Optional[BaseException] = None
    # Bounded readiness loop. No sleep is needed here; local server readiness is
    # deterministic enough for this small in-process handler.
    for _ in range(80):
        try:
            res = _http_json(host, port, "GET", "/api/health")
            if res.status == 200 and isinstance(res.body, dict) and res.body.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError) as exc:
            last = exc
    raise RuntimeError(f"server not ready; last={last!r}")


def _has_human_fields(obj: Any) -> tuple[bool, str]:
    if not isinstance(obj, dict):
        return False, "response is not a dict"
    missing = [field for field in _HUMAN_FIELDS if field not in obj]
    if missing:
        return False, "missing human fields: " + ",".join(missing)
    if not str(obj.get("summary") or "").strip():
        return False, "summary is empty"
    if not str(obj.get("next_hint") or "").strip():
        return False, "next_hint is empty"
    if not isinstance(obj.get("state_delta"), dict):
        return False, "state_delta is not a dict"
    return True, "summary+next_hint+reason_code+state_delta present"


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    name_s = str(name)
    return {
        "name": name_s,
        "ok": bool(ok),
        "points": _SCORE_STEP_POINTS if ok else 0,
        "detail": str(detail),
        "player_meaning": _STEP_MEANINGS.get(name_s, "Player-facing first-session contract step."),
        "evidence": dict(evidence or {}),
    }


def _summary_copy_warnings(feedback: Mapping[str, Any]) -> list[dict[str, str]]:
    warnings: list[dict[str, str]] = []
    for label in ("after_build", "after_map_action"):
        item = feedback.get(label)
        if not isinstance(item, dict):
            continue
        summary = str(item.get("summary") or "")
        next_hint = str(item.get("next_hint") or "")
        for token in _COMMAND_TOKENS:
            if token in summary:
                warnings.append({
                    "surface": label,
                    "field": "summary",
                    "token": token,
                    "detail": "Raw command token appears in player summary.",
                })
            if token in next_hint:
                warnings.append({
                    "surface": label,
                    "field": "next_hint",
                    "token": token,
                    "detail": "Raw command token appears in next hint.",
                })
        if summary.strip().lower().endswith(" submitted"):
            warnings.append({
                "surface": label,
                "field": "summary",
                "token": "submitted",
                "detail": "Generic submitted text appears in player summary.",
            })
        if next_hint.strip().lower().endswith(" submitted"):
            warnings.append({
                "surface": label,
                "field": "next_hint",
                "token": "submitted",
                "detail": "Generic submitted text appears in next hint.",
            })
    return warnings


def _write_markdown_report(doc: Mapping[str, Any], md_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Aurion First Session Autoplayer v1")
    lines.append("")
    lines.append(f"Verdict: `{doc.get('verdict')}`")
    lines.append(f"Score: `{doc.get('first_session_score')}` / 100")
    lines.append(f"Player: `{doc.get('player_id') or ''}`")
    spawn = doc.get("spawn") if isinstance(doc.get("spawn"), dict) else {}
    lines.append(f"Spawn: `{spawn.get('x', 0)},{spawn.get('y', 0)}`")
    lines.append("")
    lines.append("## Steps")
    lines.append("")
    for step in doc.get("steps", []):
        if not isinstance(step, dict):
            continue
        mark = "PASS" if step.get("ok") else "FAIL"
        lines.append(
            f"- `{mark}` **{step.get('name')}** — {step.get('detail')} "
            f"(+{int(step.get('points') or 0)})"
        )
        meaning = str(step.get("player_meaning") or "").strip()
        if meaning:
            lines.append(f"  - Player meaning: {meaning}")
    lines.append("")
    lines.append("## Next interpretation")
    lines.append("")
    if doc.get("verdict") == "FIRST_SESSION_PLAYABLE":
        lines.append("The automated first-session path is playable enough for closed-alpha hand-off.")
    elif doc.get("verdict") == "FIRST_SESSION_NEEDS_UX_FIX":
        lines.append("The path runs, but UX feedback or guidance is weak and should be fixed before hand-off.")
    else:
        lines.append("The path is not playable yet. Fix failed steps before asking a human tester to judge fun.")
    lines.append("")
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_html_report(doc: Mapping[str, Any], html_path: Path) -> None:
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

    warnings: list[str] = []
    for item in doc.get("copy_warnings", []):
        if isinstance(item, dict):
            warnings.append(
                "<li>"
                f"{html.escape(str(item.get('surface') or ''))}."
                f"{html.escape(str(item.get('field') or ''))}: "
                f"{html.escape(str(item.get('detail') or ''))}"
                "</li>"
            )

    warnings_html = "<p>No player-copy warnings detected.</p>" if not warnings else "<ul>" + "".join(warnings) + "</ul>"
    html_doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Aurion First Session Evidence</title>
  <style>
    body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 32px; background:#0f172a; color:#e5e7eb; }}
    .card {{ border:1px solid #334155; border-radius:16px; padding:18px; background:#111827; margin-bottom:18px; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border-bottom:1px solid #334155; padding:10px; text-align:left; vertical-align:top; }}
    th {{ color:#93c5fd; }}
    .pass {{ color:#86efac; font-weight:800; }}
    .fail {{ color:#fca5a5; font-weight:800; }}
    code {{ color:#fef3c7; }}
  </style>
</head>
<body>
  <h1>Aurion First Session Evidence</h1>
  <div class="card">
    <p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict') or ''))}</code></p>
    <p><b>Score:</b> <code>{int(doc.get('first_session_score') or 0)} / {int(doc.get('max_score') or 100)}</code></p>
    <p><b>Player:</b> <code>{html.escape(str(doc.get('player_id') or ''))}</code></p>
  </div>
  <div class="card">
    <h2>First-session path</h2>
    <table>
      <thead><tr><th>Step</th><th>Result</th><th>Evidence</th><th>Player meaning</th><th>Points</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>Player-copy audit</h2>
    {warnings_html}
  </div>
</body>
</html>
"""
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html_doc, encoding="utf-8")


def _write_regression_ledger(doc: Mapping[str, Any], report_dir: Path) -> None:
    score = int(doc.get("first_session_score") or 0)
    failed = doc.get("failed_steps") if isinstance(doc.get("failed_steps"), list) else []
    warnings = doc.get("copy_warnings") if isinstance(doc.get("copy_warnings"), list) else []
    if score >= 100 and not failed:
        return

    reg_dir = report_dir / ".." / "regressions"
    reg_dir = reg_dir.resolve()
    reg_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# First Session Regression Ledger",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{score}` / 100",
        "",
        "## Failed steps",
        "",
    ]
    if failed:
        for name in failed:
            severity = "P0" if str(name) == "start_works" else "P1"
            lines.append(f"- `{severity}` {name}")
    else:
        lines.append("- None")
    lines.extend(["", "## Copy warnings", ""])
    if warnings:
        for item in warnings:
            if isinstance(item, dict):
                lines.append(f"- `P2` {item.get('surface')}.{item.get('field')}: {item.get('detail')}")
    else:
        lines.append("- None")
    (reg_dir / "first_session_regression_latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_autoplayer(*, workdir: Path, report_dir: Path) -> dict[str, Any]:
    """Run the first-session autoplayer and write JSON + Markdown reports."""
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
    command_feedback: dict[str, Any] = {}

    try:
        _probe_ready("127.0.0.1", port)

        beta = _http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/beta/start",
            body={"client": "first_session_autoplayer_v1", "scan_radius": 4, "version": "v13"},
        )
        beta_body = beta.body if isinstance(beta.body, dict) else {}
        player_id = str(beta_body.get("player_id") or "")
        village_id = str(beta_body.get("village_id") or "v0")
        spawn = beta_body.get("spawn") if isinstance(beta_body.get("spawn"), dict) else {}
        sx = int(spawn.get("x") or 0)
        sy = int(spawn.get("y") or 0)
        steps.append(_step(
            "start_works",
            beta.status == 200 and bool(player_id),
            f"beta/start status={beta.status} player_id={player_id or 'missing'}",
            evidence={"status": beta.status, "village_id": village_id},
        ))

        run_tick(str(workdir), str(_CONTRACT_PATH))

        profile = _http_json("127.0.0.1", port, "GET", f"/api/game/profile?player_id={player_id}")
        profile_body = profile.body if isinstance(profile.body, dict) else {}
        village_visible = profile.status == 200 and profile_body.get("registered") is True
        steps.append(_step(
            "village_visible",
            village_visible,
            f"profile status={profile.status} registered={profile_body.get('registered')}",
            evidence={"status": profile.status},
        ))

        tile = _http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id={player_id}&x={sx}&y={sy}",
        )
        tile_body = tile.body if isinstance(tile.body, dict) else {}
        hint = tile_body.get("village_state_hint") if isinstance(tile_body.get("village_state_hint"), dict) else {}
        production = hint.get("production") if isinstance(hint.get("production"), dict) else {}
        current = production.get("current") if isinstance(production.get("current"), dict) else {}
        resources_ok = all(k in current for k in ("wood", "clay", "iron", "food"))
        steps.append(_step(
            "resources_visible",
            resources_ok,
            "resources wood/clay/iron/food visible" if resources_ok else f"resource keys={sorted(current)}",
            evidence={"status": tile.status, "resource_keys": sorted(current)},
        ))

        panel = hint.get("village_panel") if isinstance(hint.get("village_panel"), dict) else {}
        suggested = panel.get("suggested_action") if isinstance(panel.get("suggested_action"), dict) else {}
        next_action_ok = bool(suggested)
        steps.append(_step(
            "next_action_visible",
            next_action_ok,
            "village panel exposes suggested_action" if next_action_ok else "suggested_action missing",
            evidence={"suggested_action_keys": sorted(suggested)},
        ))

        build = _http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={
                "player_id": player_id,
                "type": "VILLAGE_BUILD_START",
                "payload": {"village_id": village_id, "building": "farm"},
                "client_request_id": "first_session_autoplayer_build_001",
            },
        )
        build_body = build.body if isinstance(build.body, dict) else {}
        build_ok = build.status == 200 and (build_body.get("ok") is True or build_body.get("status") == "ok")
        steps.append(_step(
            "build_command_works",
            build_ok,
            f"VILLAGE_BUILD_START status={build.status} ok={build_body.get('ok')} status_text={build_body.get('status')}",
            evidence={"status": build.status, "last_action_report_written": build_body.get("last_action_report_written")},
        ))

        lar_build = _http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={player_id}")
        lar_build_body = lar_build.body if isinstance(lar_build.body, dict) else {}
        human_ok, human_detail = _has_human_fields(lar_build_body)
        command_feedback["after_build"] = {
            "summary": lar_build_body.get("summary"),
            "next_hint": lar_build_body.get("next_hint"),
            "reason_code": lar_build_body.get("reason_code"),
        }
        steps.append(_step(
            "visible_feedback_after_build",
            lar_build.status == 200 and human_ok,
            f"last_action_report after build: {human_detail}",
            evidence={"status": lar_build.status},
        ))

        map_res = _http_json("127.0.0.1", port, "GET", f"/api/game/map?player_id={player_id}&cx={sx}&cy={sy}&radius=2")
        map_body = map_res.body if isinstance(map_res.body, dict) else {}
        tiles = map_body.get("tiles")
        map_ok = map_res.status == 200 and isinstance(map_body, dict) and (isinstance(tiles, list) or "schema" in map_body)
        steps.append(_step(
            "map_loads",
            map_ok,
            f"map status={map_res.status} tile_count={len(tiles) if isinstance(tiles, list) else 'n/a'}",
            evidence={"status": map_res.status},
        ))

        adj = _http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id={player_id}&x={sx + 1}&y={sy}",
        )
        adj_ok = adj.status == 200 and isinstance(adj.body, dict) and bool(adj.body)
        travel = _http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={
                "player_id": player_id,
                "type": "TRAVEL_START",
                "payload": {"to_x": sx + 1, "to_y": sy},
                "client_request_id": "first_session_autoplayer_travel_001",
            },
        )
        travel_body = travel.body if isinstance(travel.body, dict) else {}
        travel_ok = adj_ok and travel.status == 200 and (travel_body.get("ok") is True or travel_body.get("status") == "ok")
        steps.append(_step(
            "map_action_works",
            travel_ok,
            f"adjacent tile status={adj.status}; TRAVEL_START status={travel.status}",
            evidence={"last_action_report_written": travel_body.get("last_action_report_written")},
        ))

        lar_travel = _http_json("127.0.0.1", port, "GET", f"/api/game/last_action_report?player_id={player_id}")
        lar_travel_body = lar_travel.body if isinstance(lar_travel.body, dict) else {}
        report_ok, report_detail = _has_human_fields(lar_travel_body)
        command_feedback["after_map_action"] = {
            "summary": lar_travel_body.get("summary"),
            "next_hint": lar_travel_body.get("next_hint"),
            "reason_code": lar_travel_body.get("reason_code"),
        }
        steps.append(_step(
            "feedback_report_exists",
            lar_travel.status == 200 and report_ok,
            f"last_action_report after map action: {report_detail}",
            evidence={"status": lar_travel.status, "schema": lar_travel_body.get("schema")},
        ))

        export = _http_json("127.0.0.1", port, "GET", "/api/game/export?stage=MVP_READY")
        export_body = export.body if isinstance(export.body, dict) else {}
        next_hint = str(lar_travel_body.get("next_hint") or "").strip()
        export_schema = str(export_body.get("schema") or export_body.get("error") or "")
        next_after_report_ok = bool(next_hint) and export.status in (200, 409) and bool(export_schema)
        steps.append(_step(
            "next_action_after_report_exists",
            next_after_report_ok,
            f"next_hint={'present' if next_hint else 'missing'}; export status={export.status} schema={export_schema or 'missing'}",
            evidence={"export_status": export.status, "export_schema": export_schema},
        ))
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2.0)

    score = sum(int(s.get("points") or 0) for s in steps)
    verdict = classify_score(score)
    failed = [str(s.get("name")) for s in steps if not s.get("ok")]
    copy_warnings = _summary_copy_warnings(command_feedback)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": score >= 90 and not failed and not copy_warnings,
        "verdict": verdict,
        "first_session_score": score,
        "max_score": 100,
        "player_id": player_id,
        "village_id": village_id,
        "spawn": {"x": sx, "y": sy},
        "steps": steps,
        "failed_steps": failed,
        "command_feedback": command_feedback,
        "copy_ok": not copy_warnings,
        "copy_warnings": copy_warnings,
        "determinism": {
            "seed": _SEED,
            "wall_clock_used_for_truth": False,
            "network": "local in-process HTTP only",
            "direct_core_state_mutation": False,
        },
    }

    json_path = report_dir / "first_session_report.json"
    md_path = report_dir / "first_session_report.md"
    html_path = report_dir / "first_session_report.html"
    json_path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    _write_markdown_report(doc, md_path)
    _write_html_report(doc, html_path)
    _write_regression_ledger(doc, report_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion First Session Autoplayer v1")
    parser.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "first_session_autoplayer_v1"))
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "first_session_autoplay"))
    args = parser.parse_args(argv)
    try:
        doc = run_autoplayer(workdir=Path(str(args.workdir)), report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "first_session_autoplayer_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "first_session_score": doc["first_session_score"],
            "failed_steps": doc["failed_steps"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[FIRST_SESSION_AUTOPLAYER] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
