"""Aurion Game API playtest 60s contract v1.

Purpose
-------
Run the core single-player game loop end-to-end via the HTTP API in ~60 s.

Sequence (local mode, all steps):
  api_health → game_health → new_player → tick_register →
  profile → map_scan → tile_explain →
  travel_start → tick_travel → profile_arrived →
  dungeon_enter → tick_dungeon →
  export

In --base-url (external) mode: HTTP-only steps run; steps that require
in-process tick progression are reported as blocked_missing_public_contract.
Downstream steps blocked by a failed prerequisite are reported as
skipped_dependency_blocked.

Writes a JSON proof report. No game mechanics are changed.
"""

from __future__ import annotations

import argparse
import http.client
import json
import shutil
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Mapping, MutableSequence, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from clients.game_api.service import _ServerConfig, create_server
from game.mvp.tick_runner import init_workdir

_SEED = 1            # seed=1 guarantees a dungeon POI within r=4 (tested)
_SCAN_RADIUS = 4
_DEFAULT_TIER = 1


# ---------------------------------------------------------------------------
# HTTP helpers (inline — no test-only imports)
# ---------------------------------------------------------------------------

def _json_bytes(obj: Mapping[str, Any]) -> bytes:
    return canonical_dumps(dict(obj)).encode("utf-8")


def _json_loads(raw: bytes) -> Any:
    return json.loads(raw.decode("utf-8"))


def _http_json(
    host: str,
    port: int,
    method: str,
    path: str,
    *,
    body: Optional[Mapping[str, Any]] = None,
    timeout_seconds: int = 10,
) -> tuple[int, Any, dict[str, str]]:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if body is not None:
        data = _json_bytes(body)
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(host, int(port), timeout=int(timeout_seconds))
    try:
        conn.request(str(method).upper(), path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        hdrs = {str(k).lower(): str(v) for k, v in resp.getheaders()}
        try:
            obj = _json_loads(raw) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            obj = {}
        return int(resp.status), obj, hdrs
    finally:
        conn.close()


def _probe_ready(host: str, port: int) -> None:
    last_err: Optional[BaseException] = None
    for _ in range(80):
        try:
            st, obj, _ = _http_json(host, port, "GET", "/api/health", timeout_seconds=1)
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError) as e:
            last_err = e
            continue
    raise RuntimeError(f"Game API not ready at {host}:{port}; last_err={last_err!r}")


# ---------------------------------------------------------------------------
# Step recording helpers
# ---------------------------------------------------------------------------

def _record_http(
    steps: MutableSequence[dict[str, Any]],
    *,
    name: str,
    host: str,
    port: int,
    method: str,
    path: str,
    expected_status: int,
    body: Optional[Mapping[str, Any]] = None,
    timeout_seconds: int = 10,
) -> tuple[bool, Any]:
    st, obj, _ = _http_json(host, port, method, path, body=body, timeout_seconds=timeout_seconds)
    ok = (st == expected_status)
    steps.append({
        "name": str(name),
        "step_status": "ok" if ok else "fail",
        "method": str(method).upper(),
        "path": str(path),
        "http_status": int(st),
        "detail": "" if ok else f"expected {expected_status}, got {st}",
    })
    return ok, obj


def _record_tick(
    steps: MutableSequence[dict[str, Any]],
    *,
    name: str,
    tick_fn: Optional[Callable[[int], None]],
    n: int,
) -> bool:
    if tick_fn is None:
        steps.append({
            "name": str(name),
            "step_status": "blocked_missing_public_contract",
            "detail": "No public HTTP tick endpoint; tick requires in-process runner.",
        })
        return False
    tick_fn(n)
    steps.append({"name": str(name), "step_status": "ok", "detail": f"ran {n} tick(s)"})
    return True


def _record_blocked(
    steps: MutableSequence[dict[str, Any]],
    name: str,
    detail: str = "",
) -> None:
    steps.append({
        "name": str(name),
        "step_status": "blocked_missing_public_contract",
        "detail": str(detail),
    })


def _record_skipped(
    steps: MutableSequence[dict[str, Any]],
    name: str,
) -> None:
    steps.append({
        "name": str(name),
        "step_status": "skipped_dependency_blocked",
        "detail": "Required prior step was blocked or failed.",
    })


# ---------------------------------------------------------------------------
# Core playtest sequence
# ---------------------------------------------------------------------------

def run_playtest_sequence(
    *,
    host: str,
    port: int,
    tick_fn: Optional[Callable[[int], None]],
) -> dict[str, Any]:
    """Execute the playtest step sequence.

    tick_fn: callable(n) that advances n ticks in-process, or None (external
    mode).  When None, tick steps are recorded as
    blocked_missing_public_contract and dependent steps are skipped.

    Returns a summary dict (player_id, spawn, dungeon, steps, ok).
    """
    steps: list[dict[str, Any]] = []
    player_id = ""
    village_id = ""
    spawn_x = 0
    spawn_y = 0
    dungeon_x: Optional[int] = None
    dungeon_y: Optional[int] = None
    world_tick = 0

    # 1. api_health
    ok, _ = _record_http(
        steps, name="api_health", host=host, port=port,
        method="GET", path="/api/health", expected_status=200,
    )
    if not ok:
        raise RuntimeError("api_health probe failed; server not usable")

    # 2. game_health
    _, gh = _record_http(
        steps, name="game_health", host=host, port=port,
        method="GET", path="/api/game/health", expected_status=200,
    )
    world_tick = int((gh.get("tick") if isinstance(gh, dict) else 0) or 0)

    # 3. new_player
    beta_body: dict[str, Any] = {
        "client": "playtest_60s_v1",
        "scan_radius": _SCAN_RADIUS,
        "version": "v603",
    }
    ok, beta = _record_http(
        steps, name="new_player", host=host, port=port,
        method="POST", path="/api/game/beta/start", expected_status=200,
        body=beta_body,
    )
    if not ok or not isinstance(beta, dict) or beta.get("ok") is not True:
        raise RuntimeError(f"new_player (beta/start) failed: {beta!r}")
    player_id = str(beta.get("player_id") or "")
    village_id = str(beta.get("village_id") or "")
    spawn_raw = beta.get("spawn") if isinstance(beta.get("spawn"), dict) else {}
    spawn_x = int((spawn_raw or {}).get("x") or 0)
    spawn_y = int((spawn_raw or {}).get("y") or 0)
    if not player_id:
        raise RuntimeError(f"new_player returned empty player_id: {beta!r}")

    # 4. tick_register — process REGISTER command
    _record_tick(steps, name="tick_register", tick_fn=tick_fn, n=1)

    # 5. profile
    prof_path = f"/api/game/profile?player_id={player_id}"
    _, prof = _record_http(
        steps, name="profile", host=host, port=port,
        method="GET", path=prof_path, expected_status=200,
    )
    if isinstance(prof, dict) and prof.get("village_id"):
        village_id = str(prof.get("village_id") or village_id)

    # 6. map_scan — find dungeon POI
    map_path = (
        f"/api/game/map?cx={spawn_x}&cy={spawn_y}"
        f"&r={_SCAN_RADIUS}&player_id={player_id}"
    )
    ok_map, gmap = _record_http(
        steps, name="map_scan", host=host, port=port,
        method="GET", path=map_path, expected_status=200,
    )
    if ok_map and isinstance(gmap, dict):
        tiles = gmap.get("tiles") or []
        dung_tiles = [
            t for t in tiles
            if isinstance(t, dict) and (t.get("poi") or {}).get("type") == "dungeon"
        ]
        if dung_tiles:
            dungeon_x = int(dung_tiles[0]["x"])
            dungeon_y = int(dung_tiles[0]["y"])

    # 7. tile_explain at spawn position
    te_path = (
        f"/api/game/map/tile_explain"
        f"?player_id={player_id}&x={spawn_x}&y={spawn_y}"
    )
    _record_http(
        steps, name="tile_explain", host=host, port=port,
        method="GET", path=te_path, expected_status=200,
    )

    # 8–12. travel + dungeon loop — requires dungeon tile + tick support
    if dungeon_x is None or dungeon_y is None:
        _record_blocked(
            steps, "travel_start",
            detail="No dungeon POI found in map_scan; travel target unavailable.",
        )
        for name in ("tick_travel", "profile_arrived", "dungeon_enter", "tick_dungeon"):
            _record_skipped(steps, name)
    else:
        # 8. travel_start
        travel_body: dict[str, Any] = {
            "player_id": player_id,
            "type": "TRAVEL_START",
            "payload": {"to_x": dungeon_x, "to_y": dungeon_y},
            "client_request_id": "playtest_60s_travel_1",
        }
        ok_tr, _ = _record_http(
            steps, name="travel_start", host=host, port=port,
            method="POST", path="/api/game/command", expected_status=200,
            body=travel_body,
        )

        # 9. tick_travel — advance enough ticks for player to arrive
        if ok_tr:
            dist = abs(dungeon_x - spawn_x) + abs(dungeon_y - spawn_y)
            travel_ticks = max(1, dist) * 5 + 2
            tick_ok = _record_tick(
                steps, name="tick_travel", tick_fn=tick_fn, n=travel_ticks,
            )
        else:
            _record_skipped(steps, "tick_travel")
            tick_ok = False

        # 10. profile_arrived — verify player reached dungeon tile
        if tick_ok:
            ok_pa, prof2 = _record_http(
                steps, name="profile_arrived", host=host, port=port,
                method="GET",
                path=f"/api/game/profile?player_id={player_id}",
                expected_status=200,
            )
            arrived = (
                ok_pa
                and isinstance(prof2, dict)
                and int(prof2.get("px") or -99999) == dungeon_x
                and int(prof2.get("py") or -99999) == dungeon_y
                and not (prof2.get("travel") or {}).get("active")
            )
            if ok_pa and not arrived:
                steps[-1]["step_status"] = "fail"
                steps[-1]["detail"] = (
                    f"Player not at dungeon {dungeon_x},{dungeon_y}; "
                    f"px={prof2.get('px')},py={prof2.get('py')}"
                )
        else:
            _record_skipped(steps, "profile_arrived")
            arrived = False

        # 11. dungeon_enter — minimal payload; MVP fill resolves hero/village/squad
        if arrived or (tick_ok and not ok_pa):
            enter_body: dict[str, Any] = {
                "player_id": player_id,
                "type": "DUNGEON_ENTER",
                "payload": {"x": dungeon_x, "y": dungeon_y, "tier": _DEFAULT_TIER},
                "client_request_id": "playtest_60s_denter_1",
            }
            ok_de, _ = _record_http(
                steps, name="dungeon_enter", host=host, port=port,
                method="POST", path="/api/game/command", expected_status=200,
                body=enter_body,
            )
            # 12. tick_dungeon — process dungeon enter event
            if ok_de:
                _record_tick(steps, name="tick_dungeon", tick_fn=tick_fn, n=1)
            else:
                _record_skipped(steps, "tick_dungeon")
        else:
            _record_skipped(steps, "dungeon_enter")
            _record_skipped(steps, "tick_dungeon")

    # 13. export
    _record_http(
        steps, name="export", host=host, port=port,
        method="GET", path="/api/game/export?stage=MVP_READY&latest=1",
        expected_status=200, timeout_seconds=15,
    )

    failed = [s["name"] for s in steps if s.get("step_status") == "fail"]
    overall_ok = len(failed) == 0

    return {
        "schema": "game_api_playtest_60s_contract_v1",
        "ok": overall_ok,
        "player_id": player_id,
        "village_id": village_id,
        "spawn": {"x": spawn_x, "y": spawn_y},
        "dungeon": (
            {"x": dungeon_x, "y": dungeon_y}
            if dungeon_x is not None else None
        ),
        "world_tick_at_start": world_tick,
        "steps": steps,
        "failed_steps": failed,
        "notes": [
            "Tick steps use in-process runner in local mode.",
            "tick_* steps are blocked_missing_public_contract in --base-url mode.",
            "DUNGEON_ENTER uses minimal payload {x, y, tier}; MVP fill resolves hero/village/squad.",
        ],
    }


# ---------------------------------------------------------------------------
# Local server runner
# ---------------------------------------------------------------------------

def run_local_server_playtest(
    *,
    workdir: Path,
    report_path: Path,
    reset_workdir: bool = False,
) -> dict[str, Any]:
    """Start an ephemeral local server, run the full sequence, write report."""
    from game.mvp.tick_runner import run_tick as _run_tick

    if reset_workdir and workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    if not (workdir / "world.json").exists():
        init_workdir(str(workdir), seed=_SEED, season_length_ticks=1000)
        # Enable dungeon runs (disabled by world_config defaults).
        (workdir / "world_config.json").write_text(
            json.dumps(
                {"schema": "world_config_v1", "dungeon": {"run_enabled": True}},
                sort_keys=True,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")

    def _tick(n: int) -> None:
        for _ in range(int(n)):
            _run_tick(str(workdir), contract_path)

    cfg = _ServerConfig(workdir=str(workdir), web_root=None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()
    try:
        _probe_ready("127.0.0.1", port)
        doc = run_playtest_sequence(
            host="127.0.0.1",
            port=port,
            tick_fn=_tick,
        )
    finally:
        httpd.shutdown()
        httpd.server_close()
        server_thread.join(timeout=2.0)

    _write_report(report_path, doc)
    return doc


def run_external_playtest(
    *,
    base_url: str,
    report_path: Path,
) -> dict[str, Any]:
    """Probe an existing server; tick steps reported as blocked."""
    from urllib.parse import urlsplit

    parsed = urlsplit(base_url)
    if not parsed.hostname or not parsed.port:
        raise ValueError(f"base_url must include host and port: {base_url!r}")
    host = str(parsed.hostname)
    port = int(parsed.port)

    _probe_ready(host, port)
    doc = run_playtest_sequence(host=host, port=port, tick_fn=None)
    _write_report(report_path, doc)
    return doc


# ---------------------------------------------------------------------------
# Report writer
# ---------------------------------------------------------------------------

def _write_report(path: Path, doc: Mapping[str, Any]) -> None:
    safe_path = guard_repo_write(Path(path))
    safe_path.parent.mkdir(parents=True, exist_ok=True)
    safe_path.write_text(canonical_dumps(dict(doc)) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Aurion Game API playtest 60s contract v1"
    )
    parser.add_argument(
        "--base-url", default="",
        help="Probe an existing server (tick steps become blocked_missing_public_contract).",
    )
    parser.add_argument(
        "--workdir",
        default=str(ROOT / "tmp" / "game_api_playtest_60s_contract_v1"),
    )
    parser.add_argument(
        "--report",
        default=str(ROOT / "reports" / "game_api_playtest_60s_contract_v1.json"),
    )
    parser.add_argument("--reset-workdir", action="store_true")
    args = parser.parse_args(argv)

    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        if str(args.base_url).strip():
            doc = run_external_playtest(
                base_url=str(args.base_url).strip().rstrip("/"),
                report_path=report_path,
            )
        else:
            doc = run_local_server_playtest(
                workdir=guard_repo_write(Path(str(args.workdir)).resolve()),
                report_path=report_path,
                reset_workdir=bool(args.reset_workdir),
            )
        status = "PASS" if doc.get("ok") else "PARTIAL"
        print(f"[PLAYTEST_60S] {status}")
        summary = {
            "report": str(report_path),
            "player_id": doc.get("player_id"),
            "steps": len(doc.get("steps") or []),
            "failed": doc.get("failed_steps"),
        }
        print(canonical_dumps(summary))
        return 0 if doc.get("ok") else 1
    except (
        OSError, ValueError, TypeError, KeyError,
        RuntimeError, AssertionError,
        http.client.HTTPException, json.JSONDecodeError,
    ) as e:
        print(f"[PLAYTEST_60S] FAIL {type(e).__name__} {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
