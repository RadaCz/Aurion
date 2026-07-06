"""Aurion Game API smoke contract v1.

Purpose:
- Start a local ephemeral Game API server, or probe an already running server.
- Execute a deterministic HTTP smoke path that mirrors the commands a tester can
  reproduce with curl.
- Write a JSON proof report for regression triage.

This tool is intentionally outside game mechanics. It must not change tick rules,
command semantics, economy, combat, DAO, or frontend behavior.
"""

from __future__ import annotations

import argparse
import http.client
import json
import shutil
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, MutableSequence, Optional, Sequence
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from clients.game_api.service import _ServerConfig, create_server
from game.mvp.tick_runner import init_workdir


def _default_workdir() -> Path:
    """Game-state workdir outside repo root (engine refuses repo-root writes)."""
    return ROOT.parent / "_aurion_work_root" / "game_api_curl_smoke_contract_v1"


def _is_inside_repo_root(path: Path) -> bool:
    try:
        path.resolve().relative_to(ROOT.resolve())
        return True
    except ValueError:
        return False


@dataclass(frozen=True)
class HttpResult:
    status: int
    raw: bytes
    headers: dict[str, str]


@dataclass(frozen=True)
class BaseTarget:
    host: str
    port: int
    prefix: str


def _json_bytes(obj: Mapping[str, Any]) -> bytes:
    return canonical_dumps(dict(obj)).encode("utf-8")


def _json_loads(raw: bytes) -> Any:
    text = raw.decode("utf-8")
    return json.loads(text)


def _base_target(base_url: str) -> BaseTarget:
    parsed = urlsplit(base_url)
    if not parsed.hostname or not parsed.port:
        raise ValueError(f"base_url must include host and port: {base_url!r}")
    prefix = str(parsed.path or "").rstrip("/")
    return BaseTarget(host=str(parsed.hostname), port=int(parsed.port), prefix=prefix)


def _target_path(target: BaseTarget, path: str) -> str:
    p = str(path or "/")
    if not p.startswith("/"):
        p = "/" + p
    if not target.prefix:
        return p
    return target.prefix + p


def _http_request(
    target: BaseTarget,
    method: str,
    path: str,
    *,
    body: Optional[Mapping[str, Any]] = None,
    timeout_seconds: int = 10,
) -> HttpResult:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if body is not None:
        data = _json_bytes(body)
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(target.host, int(target.port), timeout=int(timeout_seconds))
    try:
        conn.request(str(method).upper(), _target_path(target, path), body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        hdrs: dict[str, str] = {}
        for key, value in resp.getheaders():
            hdrs[str(key).lower()] = str(value)
        return HttpResult(status=int(resp.status), raw=raw, headers=hdrs)
    finally:
        conn.close()


def _http_json(
    target: BaseTarget,
    method: str,
    path: str,
    *,
    body: Optional[Mapping[str, Any]] = None,
    timeout_seconds: int = 10,
) -> tuple[int, Any, dict[str, str]]:
    res = _http_request(target, method, path, body=body, timeout_seconds=timeout_seconds)
    obj = _json_loads(res.raw) if res.raw else {}
    return int(res.status), obj, dict(res.headers)


def _probe_ready(target: BaseTarget) -> None:
    last_err: Optional[BaseException] = None
    for _idx in range(80):
        try:
            st, obj, _hdrs = _http_json(target, "GET", "/api/health", timeout_seconds=1)
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError, json.JSONDecodeError) as e:
            last_err = e
            continue
    raise RuntimeError(f"Game API did not become ready at {target.host}:{target.port}; last_err={last_err!r}")


def _expect_json_probe(
    probes: MutableSequence[dict[str, Any]],
    target: BaseTarget,
    *,
    name: str,
    method: str,
    path: str,
    expected_status: int,
    body: Optional[Mapping[str, Any]] = None,
    timeout_seconds: int = 10,
) -> Any:
    st, obj, hdrs = _http_json(target, method, path, body=body, timeout_seconds=timeout_seconds)
    probes.append(
        {
            "name": str(name),
            "method": str(method).upper(),
            "path": str(path),
            "status": int(st),
            "content_type": str(hdrs.get("content-type") or ""),
            "ok": int(st) == int(expected_status),
        }
    )
    if int(st) != int(expected_status):
        raise RuntimeError(f"probe {name} expected {expected_status}, got {st}: {obj!r}")
    return obj


def _expect_raw_probe(
    probes: MutableSequence[dict[str, Any]],
    target: BaseTarget,
    *,
    name: str,
    method: str,
    path: str,
    expected_status: int,
    timeout_seconds: int = 15,
) -> bytes:
    res = _http_request(target, method, path, body=None, timeout_seconds=timeout_seconds)
    probes.append(
        {
            "name": str(name),
            "method": str(method).upper(),
            "path": str(path),
            "status": int(res.status),
            "content_type": str(res.headers.get("content-type") or ""),
            "bytes": len(res.raw),
            "ok": int(res.status) == int(expected_status),
        }
    )
    if int(res.status) != int(expected_status):
        raise RuntimeError(f"probe {name} expected {expected_status}, got {res.status}")
    return bytes(res.raw)


def _curl_json_body(body: Mapping[str, Any]) -> str:
    payload = canonical_dumps(dict(body)).strip()
    escaped = payload.replace('"', '\\"')
    return f'"{escaped}"'


def _curl_plan(base_url: str, player_id: str, spawn_x: int, spawn_y: int) -> list[str]:
    beta_body = {"client": "curl_smoke_contract_v1", "scan_radius": 3, "version": "v601"}
    return [
        f'curl -fsS "{base_url}/api/health"',
        f'curl -fsS "{base_url}/api/game/health"',
        'curl -fsS -X POST -H "Content-Type: application/json" '
        f'--data {_curl_json_body(beta_body)} "{base_url}/api/game/beta/start"',
        f'curl -fsS "{base_url}/api/game/profile?player_id={player_id}"',
        f'curl -fsS "{base_url}/api/game/map?cx={spawn_x}&cy={spawn_y}&r=3&player_id={player_id}"',
        f'curl -fsS "{base_url}/api/game/map/tile_explain?player_id={player_id}&x={spawn_x}&y={spawn_y}"',
        f'curl -fsS "{base_url}/api/game/export?stage=MVP_READY&latest=1"',
    ]


def _write_report(path: Path, doc: Mapping[str, Any]) -> None:
    safe_path = guard_repo_write(Path(path))
    safe_path.parent.mkdir(parents=True, exist_ok=True)
    safe_path.write_text(canonical_dumps(dict(doc)) + "\n", encoding="utf-8")


def run_contract_smoke(
    *,
    base_url: str,
    report_path: Path,
    include_export: bool,
) -> dict[str, Any]:
    target = _base_target(base_url)
    _probe_ready(target)
    probes: list[dict[str, Any]] = []

    health = _expect_json_probe(
        probes,
        target,
        name="health",
        method="GET",
        path="/api/health",
        expected_status=200,
    )
    game_health = _expect_json_probe(
        probes,
        target,
        name="game_health",
        method="GET",
        path="/api/game/health",
        expected_status=200,
    )
    beta_body = {"client": "curl_smoke_contract_v1", "scan_radius": 3, "version": "v601"}
    beta = _expect_json_probe(
        probes,
        target,
        name="beta_start",
        method="POST",
        path="/api/game/beta/start",
        expected_status=200,
        body=beta_body,
    )
    if not isinstance(beta, dict) or beta.get("ok") is not True:
        raise RuntimeError(f"beta_start returned invalid payload: {beta!r}")
    player_id = str(beta.get("player_id") or "")
    if not player_id:
        raise RuntimeError("beta_start returned empty player_id")
    spawn = beta.get("spawn") if isinstance(beta.get("spawn"), dict) else {}
    spawn_x = int((spawn or {}).get("x") or 0)
    spawn_y = int((spawn or {}).get("y") or 0)

    profile = _expect_json_probe(
        probes,
        target,
        name="profile",
        method="GET",
        path=f"/api/game/profile?player_id={player_id}",
        expected_status=200,
    )
    if not isinstance(profile, dict) or profile.get("registered") is not True:
        raise RuntimeError(f"profile did not confirm registration: {profile!r}")

    game_map = _expect_json_probe(
        probes,
        target,
        name="map",
        method="GET",
        path=f"/api/game/map?cx={spawn_x}&cy={spawn_y}&r=3&player_id={player_id}",
        expected_status=200,
    )
    if not isinstance(game_map, dict) or not isinstance(game_map.get("tiles"), list):
        raise RuntimeError(f"map returned invalid payload: {game_map!r}")

    tile_explain = _expect_json_probe(
        probes,
        target,
        name="tile_explain",
        method="GET",
        path=f"/api/game/map/tile_explain?player_id={player_id}&x={spawn_x}&y={spawn_y}",
        expected_status=200,
    )
    if not isinstance(tile_explain, dict) or str(tile_explain.get("schema") or "") != "tile_explain_v1":
        raise RuntimeError(f"tile_explain returned invalid schema: {tile_explain!r}")

    if include_export:
        export_raw = _expect_raw_probe(
            probes,
            target,
            name="export_latest",
            method="GET",
            path="/api/game/export?stage=MVP_READY&latest=1",
            expected_status=200,
            timeout_seconds=15,
        )
        export_obj = _json_loads(export_raw)
        if not isinstance(export_obj, dict) or str(export_obj.get("schema") or "") != "game_export_response_v1":
            raise RuntimeError(f"export returned invalid payload: {export_obj!r}")
        if not str(export_obj.get("bundle_sha256") or ""):
            raise RuntimeError(f"export missing bundle_sha256: {export_obj!r}")
        if not str(export_obj.get("world_snapshot_sha256") or ""):
            raise RuntimeError(f"export missing world_snapshot_sha256: {export_obj!r}")

    doc = {
        "schema": "game_api_curl_smoke_contract_v1",
        "ok": True,
        "base_url": str(base_url),
        "player_id": player_id,
        "spawn": {"x": spawn_x, "y": spawn_y},
        "world_tick": int((game_health.get("tick") if isinstance(game_health, dict) else 0) or 0),
        "probes": list(probes),
        "curl_plan": _curl_plan(str(base_url).rstrip("/"), player_id, spawn_x, spawn_y),
        "notes": [
            "Smoke changes no game mechanics.",
            "Curl plan is reproducible against the same running server.",
        ],
    }
    _write_report(report_path, doc)
    return doc


def run_local_server_smoke(*, workdir: Path, report_path: Path, reset_workdir: bool) -> dict[str, Any]:
    if reset_workdir and workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    if not (workdir / "world.json").exists():
        init_workdir(str(workdir), seed=601, season_length_ticks=1000)

    cfg = _ServerConfig(workdir=str(workdir), web_root=None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()
    base_url = f"http://127.0.0.1:{int(port)}"
    try:
        return run_contract_smoke(base_url=base_url, report_path=report_path, include_export=True)
    finally:
        httpd.shutdown()
        httpd.server_close()
        server_thread.join(timeout=2.0)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Game API curl/smoke contract v1")
    parser.add_argument("--base-url", default="", help="Probe an existing server instead of starting a local ephemeral server.")
    parser.add_argument("--workdir", default="", help=f"Local game workdir (default: {_default_workdir()}, outside repo)")
    parser.add_argument("--report", default=str(ROOT / "reports" / "game_api_curl_smoke_contract_v1.json"))
    parser.add_argument("--reset-workdir", action="store_true")
    parser.add_argument("--allow-repo-workdir", action="store_true",
                        help="Permit --workdir inside repo root (engine still refuses repo-root writes)")
    parser.add_argument("--include-export", action="store_true", help="Include export probe when using --base-url.")
    args = parser.parse_args(argv)

    try:
        report_path = Path(str(args.report)).resolve()
        if str(args.base_url).strip():
            doc = run_contract_smoke(
                base_url=str(args.base_url).strip().rstrip("/"),
                report_path=report_path,
                include_export=bool(args.include_export),
            )
        else:
            workdir = Path(str(args.workdir)).resolve() if str(args.workdir).strip() else _default_workdir().resolve()
            if _is_inside_repo_root(workdir) and not args.allow_repo_workdir:
                raise ValueError(
                    f"--workdir is inside repo root ({workdir}). "
                    f"Use {_default_workdir()} or pass --allow-repo-workdir."
                )
            doc = run_local_server_smoke(
                workdir=workdir,
                report_path=report_path,
                reset_workdir=bool(args.reset_workdir),
            )
        print("[SMOKE_CONTRACT] PASS")
        print(canonical_dumps({"report": str(report_path), "player_id": doc.get("player_id"), "probes": len(doc.get("probes") or [])}))
        for cmd in doc.get("curl_plan") or []:
            print("[CURL_PLAN] " + str(cmd))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, http.client.HTTPException, json.JSONDecodeError) as e:
        print("[SMOKE_CONTRACT] FAIL", type(e).__name__, str(e))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
