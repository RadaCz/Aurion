"""Aurion After-Action Report Contract v1.

Purpose
-------
Verify that every player action produces a readable, actionable report:
  - what was done (action_type)
  - who did it (player_id)
  - at what tick (tick)
  - status (ok/fail)
  - summary (human-readable)
  - state change or reason code (state_delta / reason_code)
  - next suggested action (next_hint)

Sequence (local ephemeral server):
  new_player → tick → profile → tile_explain (at spawn) → game_export

Then probe whatever report/state surfaces are available and check field coverage.

If the report surface does NOT yet expose all required fields, the tool
documents the gap in reports/AFTER_ACTION_REPORT_GAP_613.md and emits
gap_documented=True so tests can assert honest inventory rather than false pass.

Exit codes:
  0 — all required fields present
  1 — gap found but documented (expected during feature build-out)
  2 — exception
"""

from __future__ import annotations

import argparse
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
from game.mvp.tick_runner import init_workdir

_SEED = 1
_REQUIRED_REPORT_FIELDS = [
    "action_type",
    "player_id",
    "tick",
    "status",
    "summary",
]
_DESIRED_REPORT_FIELDS = [
    "state_delta",
    "reason_code",
    "next_hint",
]


def _http_json(host: str, port: int, method: str, path: str, *, body: Optional[Mapping[str, Any]] = None) -> tuple[int, Any]:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if body is not None:
        data = canonical_dumps(dict(body)).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(host, int(port), timeout=10)
    try:
        conn.request(str(method).upper(), path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        try:
            obj = json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            obj = {}
        return int(resp.status), obj
    finally:
        conn.close()


def _probe_ready(host: str, port: int) -> None:
    last: Optional[BaseException] = None
    for _ in range(80):
        try:
            st, obj = _http_json(host, port, "GET", "/api/health")
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError) as e:
            last = e
    raise RuntimeError(f"server not ready; last={last!r}")


def _check_fields(obj: Any, fields: list[str]) -> tuple[list[str], list[str]]:
    if not isinstance(obj, dict):
        return [], list(fields)
    present = [f for f in fields if f in obj]
    missing = [f for f in fields if f not in obj]
    return present, missing


def run_contract(
    *,
    workdir: Path,
    report_path: Path,
    gap_path: Path,
    reset_workdir: bool = False,
) -> dict[str, Any]:
    from game.mvp.tick_runner import run_tick as _run_tick

    if reset_workdir and workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    if not (workdir / "world.json").exists():
        init_workdir(str(workdir), seed=_SEED, season_length_ticks=1000)
        (workdir / "world_config.json").write_text(
            json.dumps(
                {"schema": "world_config_v1", "dungeon": {"run_enabled": True}},
                sort_keys=True,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")

    def _tick(n: int = 1) -> None:
        for _ in range(n):
            _run_tick(str(workdir), contract_path)

    cfg = _ServerConfig(workdir=str(workdir), web_root=None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    probe_surfaces: list[dict[str, Any]] = []
    try:
        _probe_ready("127.0.0.1", port)

        # 1. new_player
        _, beta = _http_json("127.0.0.1", port, "POST", "/api/game/beta/start",
                             body={"client": "after_action_v1", "scan_radius": 4, "version": "v613"})
        player_id = str((beta or {}).get("player_id") or "")
        spawn_raw = (beta or {}).get("spawn") or {}
        sx, sy = int(spawn_raw.get("x") or 0), int(spawn_raw.get("y") or 0)
        _tick(1)

        # 2. profile surface
        _, prof = _http_json("127.0.0.1", port, "GET", f"/api/game/profile?player_id={player_id}")
        if isinstance(prof, dict):
            probe_surfaces.append({"source": "profile", "data": prof})

        # 3. tile_explain — most complete "state" surface
        _, te = _http_json("127.0.0.1", port, "GET",
                           f"/api/game/map/tile_explain?player_id={player_id}&x={sx}&y={sy}")
        if isinstance(te, dict):
            probe_surfaces.append({"source": "tile_explain", "data": te})

        # 4. game_export — proof surface
        _, exp = _http_json("127.0.0.1", port, "GET", "/api/game/export?stage=MVP_READY&latest=1")
        if isinstance(exp, dict):
            probe_surfaces.append({"source": "game_export", "data": exp})

        # 5. command_response — issue TRAVEL_START, capture direct response
        _, cmd = _http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={
                "player_id": player_id,
                "type": "TRAVEL_START",
                "payload": {"to_x": sx + 1, "to_y": sy},
                "client_request_id": "after_action_travel_001",
            },
        )
        if isinstance(cmd, dict):
            probe_surfaces.append({"source": "command_response", "data": cmd})

        # 6. last_action_report — dedicated endpoint (618)
        _, lar = _http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/last_action_report?player_id={player_id}",
        )
        if isinstance(lar, dict):
            probe_surfaces.append({"source": "last_action_report", "data": lar})

    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2.0)

    # Assess field coverage across all surfaces combined.
    combined: dict[str, Any] = {}
    for surf in probe_surfaces:
        d = surf.get("data") or {}
        combined.update(d)

    present_req, missing_req = _check_fields(combined, _REQUIRED_REPORT_FIELDS)
    present_des, missing_des = _check_fields(combined, _DESIRED_REPORT_FIELDS)
    all_fields_present = len(missing_req) == 0

    gap_fields = sorted(missing_req + missing_des)

    doc: dict[str, Any] = {
        "schema": "after_action_report_contract_v1",
        "ok": all_fields_present,
        "gap_documented": not all_fields_present,
        "player_id": player_id,
        "required_fields_present": sorted(present_req),
        "required_fields_missing": sorted(missing_req),
        "desired_fields_present": sorted(present_des),
        "desired_fields_missing": sorted(missing_des),
        "surfaces_probed": [s["source"] for s in probe_surfaces],
    }

    safe_report = guard_repo_write(Path(report_path))
    safe_report.parent.mkdir(parents=True, exist_ok=True)
    safe_report.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    if gap_fields:
        safe_gap = guard_repo_write(Path(gap_path))
        safe_gap.parent.mkdir(parents=True, exist_ok=True)
        _write_gap_report(safe_gap, gap_fields, missing_req, missing_des, probe_surfaces)

    return doc


def _write_gap_report(path: Path, gap_fields: list[str], missing_req: list[str], missing_des: list[str], surfaces: list[dict[str, Any]]) -> None:
    lines = [
        "# AFTER ACTION REPORT GAP — 613",
        "",
        "Generated by `tools/after_action_report_contract_v1.py`.",
        "",
        "## Summary",
        "",
        "The current game API surfaces do not expose all required after-action report fields.",
        "This document inventories what is missing and where to add it.",
        "",
        "## Required Fields Missing",
        "",
    ]
    if missing_req:
        for f in sorted(missing_req):
            lines.append(f"- `{f}` — **required**, not found in any probed surface")
    else:
        lines.append("_All required fields are present._")
    lines += [
        "",
        "## Desired Fields Missing",
        "",
    ]
    if missing_des:
        for f in sorted(missing_des):
            lines.append(f"- `{f}` — desired for full UX context, not yet present")
    else:
        lines.append("_All desired fields are present._")
    lines += [
        "",
        "## Surfaces Probed",
        "",
        "| Surface | Description |",
        "|---------|-------------|",
        "| `profile` | GET /api/game/profile — player state |",
        "| `tile_explain` | GET /api/game/map/tile_explain — tile + village panel |",
        "| `game_export` | GET /api/game/export — full proof bundle |",
        "| `command_response` | POST /api/game/command — direct command response |",
        "| `last_action_report` | GET /api/game/last_action_report — 618 endpoint |",
        "",
        "## Next Steps",
        "",
        "Add the missing fields to the `tile_explain` village panel or introduce a",
        "dedicated `GET /api/game/last_action_report?player_id=...` endpoint that",
        "returns a structured after-action summary for display in the UI.",
        "",
        "Fields needed in the response:",
        "",
    ]
    for f in gap_fields:
        lines.append(f"- `{f}`")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion After-Action Report Contract v1")
    parser.add_argument("--workdir", default=str(ROOT / "tmp" / "after_action_report_contract_v1"))
    parser.add_argument("--report", default=str(ROOT / "reports" / "after_action_report_contract_v1.json"))
    parser.add_argument("--gap", default=str(ROOT / "reports" / "AFTER_ACTION_REPORT_GAP_613.md"))
    parser.add_argument("--reset-workdir", action="store_true")
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        gap_path = guard_repo_write(Path(str(args.gap)).resolve())
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        doc = run_contract(workdir=workdir, report_path=report_path, gap_path=gap_path,
                           reset_workdir=bool(args.reset_workdir))
        print(f"[AFTER_ACTION] ok={doc['ok']}  gap_documented={doc['gap_documented']}")
        if doc["required_fields_missing"]:
            print(f"[AFTER_ACTION] MISSING REQUIRED: {doc['required_fields_missing']}")
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[AFTER_ACTION] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
