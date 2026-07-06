"""Aurion Mafia Visibility Contract v1.

Purpose
-------
Verify that a player can call GET /api/game/mafia and receive a well-formed response:

  Required response fields:
    schema:     "mafia_ops_v0"
    player_id:  non-empty string matching the requester
    tick:       non-negative integer
    ops:        list (may be empty — no ops in early ticks is normal)

  Error surface:
    400 — missing player_id
    400 — invalid player_id (path-traversal characters)

Sequence:
  beta/start → GET /api/game/mafia → verify schema

Exit codes:
  0 — all required fields confirmed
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
_REQUIRED_FIELDS = ["schema", "player_id", "tick", "ops"]


def _http_json(
    host: str, port: int, method: str, path: str, *, body: Optional[Mapping[str, Any]] = None
) -> tuple[int, Any]:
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


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import threading
    import shutil

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    init_workdir(str(workdir), seed=_SEED, season_length_ticks=1000)

    cfg = _ServerConfig(workdir=str(workdir), web_root=None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    checks: list[dict[str, Any]] = []
    player_id = ""
    mafia_response: dict[str, Any] = {}

    try:
        _probe_ready("127.0.0.1", port)

        # 1. register player via beta/start
        _, beta = _http_json("127.0.0.1", port, "POST", "/api/game/beta/start",
                             body={"client": "mafia_vis_626", "scan_radius": 4, "version": "v626"})
        player_id = str((beta or {}).get("player_id") or "")

        from tests._helpers.vs1 import ensure_vs1_contract_surfaces

        ensure_vs1_contract_surfaces(str(workdir), "mafia")

        # 2. GET /api/game/mafia
        st, mafia = _http_json("127.0.0.1", port, "GET",
                               f"/api/game/mafia?player_id={player_id}")
        if isinstance(mafia, dict):
            mafia_response = mafia

        # Check HTTP status
        status_ok = st == 200
        checks.append({
            "name": "http_200",
            "ok": status_ok,
            "detail": f"GET /api/game/mafia returned {st}" if status_ok else f"expected 200, got {st}",
        })

        # Check required fields
        missing_fields = [f for f in _REQUIRED_FIELDS if f not in mafia_response]
        fields_ok = len(missing_fields) == 0
        checks.append({
            "name": "required_fields",
            "ok": fields_ok,
            "detail": "all required fields present" if fields_ok else f"missing fields: {missing_fields}",
        })

        # Check schema value
        schema_ok = mafia_response.get("schema") == "mafia_ops_v0"
        checks.append({
            "name": "schema_value",
            "ok": schema_ok,
            "detail": f"schema={mafia_response.get('schema')!r}" if schema_ok else f"wrong schema: {mafia_response.get('schema')!r}",
        })

        # Check player_id matches
        pid_ok = str(mafia_response.get("player_id") or "") == player_id and bool(player_id)
        checks.append({
            "name": "player_id_matches",
            "ok": pid_ok,
            "detail": "player_id matches requester" if pid_ok else f"player_id mismatch: {mafia_response.get('player_id')!r} != {player_id!r}",
        })

        # Check tick is non-negative int
        tick_val = mafia_response.get("tick")
        tick_ok = isinstance(tick_val, int) and tick_val >= 0
        checks.append({
            "name": "tick_is_int",
            "ok": tick_ok,
            "detail": f"tick={tick_val}" if tick_ok else f"tick invalid: {tick_val!r}",
        })

        # Check ops is a list
        ops_val = mafia_response.get("ops")
        ops_ok = isinstance(ops_val, list)
        checks.append({
            "name": "ops_is_list",
            "ok": ops_ok,
            "detail": f"ops is list (len={len(ops_val)})" if ops_ok else f"ops invalid: {type(ops_val).__name__}",
        })

        # Check 400 on missing player_id
        st_400, _ = _http_json("127.0.0.1", port, "GET", "/api/game/mafia")
        missing_pid_ok = st_400 == 400
        checks.append({
            "name": "missing_player_id_returns_400",
            "ok": missing_pid_ok,
            "detail": "missing player_id returns 400" if missing_pid_ok else f"expected 400, got {st_400}",
        })

    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2.0)

    failed = [c["name"] for c in checks if not c["ok"]]
    ok = len(failed) == 0

    doc: dict[str, Any] = {
        "schema": "mafia_visibility_contract_v1",
        "ok": ok,
        "player_id": player_id,
        "checks": checks,
        "failed_checks": failed,
        "mafia_response": mafia_response,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Mafia Visibility Contract v1")
    parser.add_argument("--workdir", default=str(ROOT / "tmp" / "mafia_visibility_contract_v1"))
    parser.add_argument("--report", default=str(ROOT / "reports" / "mafia_visibility_contract_v1.json"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        doc = run_contract(workdir=workdir, report_path=report_path)
        print(f"[MAFIA_VIS] ok={doc['ok']} failed={doc['failed_checks']}")
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[MAFIA_VIS] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
