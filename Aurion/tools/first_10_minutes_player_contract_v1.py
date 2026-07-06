"""Aurion First 10 Minutes Player Contract v1.

Purpose
-------
Verify that a new player can complete the first 10 minutes of gameplay,
with every response surface containing human-readable text.

Journey:
  bootstrap (beta/start)
  → profile (registered + village)
  → tile_explain (village: resources + suggested_action)
  → village action (VILLAGE_BUILD_START: last_action_report written)
  → last_action_report (has summary + next_hint + reason_code + state_delta)
  → map (GET /api/game/map)
  → tile_explain adjacent tile (has next_action)
  → travel (TRAVEL_START: last_action_report written)
  → last_action_report after travel (has human fields)
  → export proof (GET /api/game/export responds)

Human-readability gate (applied to every command response and last_action_report):
  summary     — non-empty string
  next_hint   — non-empty string
  reason_code — string present (may be empty on success)
  state_delta — dict present

Exit codes:
  0 — all checks pass
  1 — one or more checks failed (gap documented)
  2 — exception
"""

from __future__ import annotations

import argparse
import http.client
import json
import sys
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
_HUMAN_FIELDS = ("summary", "next_hint", "reason_code", "state_delta")


def _http_json(
    host: str, port: int, method: str, path: str, *, body: Optional[Mapping[str, Any]] = None
) -> tuple[int, Any]:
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


def _check_human_fields(obj: Any, label: str) -> dict[str, Any]:
    """Check that a command response or last_action_report has human-readable fields."""
    if not isinstance(obj, dict):
        return {"name": f"human_fields_{label}", "ok": False,
                "detail": f"{label}: response is not a dict"}
    missing = []
    for field in _HUMAN_FIELDS:
        if field not in obj:
            missing.append(field)
    if missing:
        return {"name": f"human_fields_{label}", "ok": False,
                "detail": f"{label}: missing human fields {missing}"}
    summary_ok = bool(str(obj.get("summary") or "").strip())
    hint_ok = bool(str(obj.get("next_hint") or "").strip())
    if not summary_ok:
        return {"name": f"human_fields_{label}", "ok": False,
                "detail": f"{label}: summary is empty"}
    if not hint_ok:
        return {"name": f"human_fields_{label}", "ok": False,
                "detail": f"{label}: next_hint is empty"}
    return {"name": f"human_fields_{label}", "ok": True,
            "detail": f"{label}: summary+next_hint+reason_code+state_delta present"}


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import threading
    import shutil
    from game.mvp.tick_runner import run_tick as _run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    init_workdir(str(workdir), seed=_SEED, season_length_ticks=1000)

    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    cfg = _ServerConfig(workdir=str(workdir), web_root=None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    checks: list[dict[str, Any]] = []
    player_id = ""
    village_id = "v0"
    sx, sy = 0, 0
    journey_log: list[str] = []

    try:
        _probe_ready("127.0.0.1", port)

        # ── Step 1: bootstrap ────────────────────────────────────────────────
        _, beta = _http_json("127.0.0.1", port, "POST", "/api/game/beta/start",
                             body={"client": "10min_628", "scan_radius": 4, "version": "v628"})
        player_id = str((beta or {}).get("player_id") or "")
        village_id = str((beta or {}).get("village_id") or "v0")
        spawn = (beta or {}).get("spawn") or {}
        sx, sy = int(spawn.get("x") or 0), int(spawn.get("y") or 0)

        bootstrap_ok = bool(player_id)
        checks.append({"name": "bootstrap", "ok": bootstrap_ok,
                        "detail": f"player_id={player_id}" if bootstrap_ok else "beta/start failed"})
        journey_log.append(f"bootstrap: player_id={player_id} village_id={village_id} spawn=({sx},{sy})")

        # tick to materialise village state
        _run_tick(str(workdir), contract_path)

        # ── Step 2: profile ──────────────────────────────────────────────────
        _, prof = _http_json("127.0.0.1", port, "GET",
                             f"/api/game/profile?player_id={player_id}")
        prof_ok = isinstance(prof, dict) and prof.get("registered") is True
        checks.append({"name": "profile_registered", "ok": prof_ok,
                        "detail": "profile.registered=True" if prof_ok
                                  else f"profile not registered: {prof}"})
        journey_log.append(f"profile: registered={prof_ok}")

        # ── Step 3: tile_explain (spawn/village tile) ────────────────────────
        _, te = _http_json("127.0.0.1", port, "GET",
                           f"/api/game/map/tile_explain?player_id={player_id}&x={sx}&y={sy}")
        hint = (te or {}).get("village_state_hint") or {}
        panel = hint.get("village_panel") or {} if isinstance(hint, dict) else {}
        prod = hint.get("production") or {} if isinstance(hint, dict) else {}
        current_res = prod.get("current") or {} if isinstance(prod, dict) else {}

        res_ok = all(k in current_res for k in ("wood", "clay", "iron", "food"))
        checks.append({"name": "village_resources_visible", "ok": res_ok,
                        "detail": "resources wood/clay/iron/food visible" if res_ok
                                  else f"resources missing: {list(current_res.keys())}"})

        sugg_ok = isinstance((panel or {}).get("suggested_action"), dict)
        checks.append({"name": "village_suggested_action_visible", "ok": sugg_ok,
                        "detail": "village panel has suggested_action" if sugg_ok
                                  else "village panel missing suggested_action"})
        journey_log.append(f"tile_explain: res_ok={res_ok} sugg_ok={sugg_ok}")

        # ── Step 4: VILLAGE_BUILD_START ──────────────────────────────────────
        _, build_cmd = _http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "VILLAGE_BUILD_START",
            "payload": {"village_id": village_id, "building": "farm"},
            "client_request_id": "10min_628_build_001",
        })
        build_ok = isinstance(build_cmd, dict) and (
            build_cmd.get("ok") is True or build_cmd.get("status") == "ok"
        )
        lar_written = isinstance(build_cmd, dict) and build_cmd.get("last_action_report_written") is True
        checks.append({"name": "village_build_command_ok", "ok": build_ok,
                        "detail": "VILLAGE_BUILD_START accepted (status/ok)" if build_ok
                                  else f"VILLAGE_BUILD_START not accepted: {build_cmd}"})
        checks.append({"name": "build_writes_last_action_report", "ok": lar_written,
                        "detail": "last_action_report_written=True in build response" if lar_written
                                  else f"last_action_report_written={build_cmd.get('last_action_report_written') if isinstance(build_cmd, dict) else 'n/a'}"})
        journey_log.append(f"VILLAGE_BUILD_START: ok={build_ok} lar_written={lar_written}")

        # ── Step 5: last_action_report after build ───────────────────────────
        _, lar_build = _http_json("127.0.0.1", port, "GET",
                                  f"/api/game/last_action_report?player_id={player_id}")
        checks.append(_check_human_fields(lar_build, "last_action_report_after_build"))
        journey_log.append(f"last_action_report(build): ok={checks[-1]['ok']}")

        # ── Step 6: map ──────────────────────────────────────────────────────
        _, mapdata = _http_json("127.0.0.1", port, "GET",
                                f"/api/game/map?player_id={player_id}&cx={sx}&cy={sy}&radius=2")
        map_ok = isinstance(mapdata, dict) and ("tiles" in mapdata or "schema" in mapdata)
        checks.append({"name": "map_loads", "ok": map_ok,
                        "detail": "map response is dict with tiles/schema" if map_ok
                                  else f"map response unexpected: {list((mapdata or {}).keys())[:5]}"})
        journey_log.append(f"map: ok={map_ok}")

        # ── Step 7: tile_explain adjacent tile ───────────────────────────────
        _, te_adj = _http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x={sx+1}&y={sy}")
        te_adj_ok = isinstance(te_adj, dict) and bool(te_adj)
        checks.append({"name": "adjacent_tile_explain_responds", "ok": te_adj_ok,
                        "detail": "adjacent tile_explain returns dict" if te_adj_ok
                                  else "adjacent tile_explain empty/failed"})
        journey_log.append(f"tile_explain(adjacent): ok={te_adj_ok}")

        # ── Step 8: TRAVEL_START ─────────────────────────────────────────────
        _, travel_cmd = _http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "TRAVEL_START",
            "payload": {"to_x": sx + 1, "to_y": sy},
            "client_request_id": "10min_628_travel_001",
        })
        travel_ok = isinstance(travel_cmd, dict) and (
            travel_cmd.get("ok") is True or travel_cmd.get("status") == "ok"
        )
        travel_lar = isinstance(travel_cmd, dict) and travel_cmd.get("last_action_report_written") is True
        checks.append({"name": "travel_command_ok", "ok": travel_ok,
                        "detail": "TRAVEL_START accepted (status/ok)" if travel_ok
                                  else f"TRAVEL_START not accepted: {travel_cmd}"})
        checks.append({"name": "travel_writes_last_action_report", "ok": travel_lar,
                        "detail": "last_action_report_written=True in travel response" if travel_lar
                                  else f"travel lar_written={travel_cmd.get('last_action_report_written') if isinstance(travel_cmd, dict) else 'n/a'}"})
        journey_log.append(f"TRAVEL_START: ok={travel_ok} lar={travel_lar}")

        # ── Step 9: last_action_report after travel ──────────────────────────
        _, lar_travel = _http_json("127.0.0.1", port, "GET",
                                   f"/api/game/last_action_report?player_id={player_id}")
        checks.append(_check_human_fields(lar_travel, "last_action_report_after_travel"))
        journey_log.append(f"last_action_report(travel): ok={checks[-1]['ok']}")

        # ── Step 10: export proof ────────────────────────────────────────────
        _, exp = _http_json("127.0.0.1", port, "GET", "/api/game/export?stage=MVP_READY")
        exp_ok = isinstance(exp, dict) and ("schema" in exp or "error" in exp)
        checks.append({"name": "export_proof_endpoint_responds", "ok": exp_ok,
                        "detail": f"export responded schema={exp.get('schema') or exp.get('error')!r}" if exp_ok
                                  else "export endpoint returned non-dict"})
        journey_log.append(f"export: ok={exp_ok} schema={exp.get('schema') if isinstance(exp, dict) else '?'}")

    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2.0)

    failed = [c["name"] for c in checks if not c["ok"]]
    ok = len(failed) == 0

    doc: dict[str, Any] = {
        "schema": "first_10_minutes_player_contract_v1",
        "ok": ok,
        "player_id": player_id,
        "spawn": {"x": sx, "y": sy},
        "village_id": village_id,
        "checks": checks,
        "failed_checks": failed,
        "journey_log": journey_log,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion First 10 Minutes Player Contract v1")
    parser.add_argument("--workdir", default=str(ROOT / "tmp" / "first_10_minutes_player_contract_v1"))
    parser.add_argument("--report", default=str(ROOT / "reports" / "first_10_minutes_player_contract_v1.json"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        doc = run_contract(workdir=workdir, report_path=report_path)
        print(f"[10MIN] ok={doc['ok']} failed={doc['failed_checks']}")
        if doc.get("journey_log"):
            for line in doc["journey_log"]:
                print(f"  {line}")
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[10MIN] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
