"""Aurion Unified Product Journey Contract v1.

Purpose
-------
Orchestrate Game API + Studio as one product journey end-to-end:

  game_health → studio_health → game_new_player → game_tick_register →
  game_profile → game_map_scan → game_export →
  studio_catalog → studio_order_create → studio_orders_status →
  studio_order_verify → journey_proof

Two ephemeral HTTP servers are started on port=0. No Playwright. Pure HTTP.

Writes a JSON proof report. Exit codes:
  0 — all steps ok (or only blocked_missing_public_contract / skipped)
  1 — partial: some steps failed
  2 — exception / server startup failure
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import shutil
import sys
import threading
from http.server import HTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping, MutableSequence, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from clients.game_api.service import _ServerConfig, create_server
from game.mvp.tick_runner import init_workdir
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively

_SEED = 1
_SCAN_RADIUS = 4
_CONTRACT_SCHEMA = "unified_product_journey_contract_v1"


# ---------------------------------------------------------------------------
# HTTP helpers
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


def _probe_game_ready(host: str, port: int) -> None:
    last_err: Optional[BaseException] = None
    for _ in range(80):
        try:
            st, obj, _ = _http_json(host, port, "GET", "/api/health", timeout_seconds=1)
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError) as e:
            last_err = e
    raise RuntimeError(f"Game API not ready at {host}:{port}; last={last_err!r}")


def _probe_studio_ready(host: str, port: int) -> None:
    last_err: Optional[BaseException] = None
    for _ in range(80):
        try:
            st, obj, _ = _http_json(host, port, "GET", "/health", timeout_seconds=1)
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError) as e:
            last_err = e
    raise RuntimeError(f"Studio not ready at {host}:{port}; last={last_err!r}")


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


def _record_skipped(steps: MutableSequence[dict[str, Any]], name: str) -> None:
    steps.append({
        "name": str(name),
        "step_status": "skipped_dependency_blocked",
        "detail": "Required prior step was blocked or failed.",
    })


def _record_synthetic(
    steps: MutableSequence[dict[str, Any]],
    name: str,
    ok: bool,
    detail: str = "",
) -> None:
    steps.append({
        "name": str(name),
        "step_status": "ok" if ok else "fail",
        "method": "SYNTHETIC",
        "path": "",
        "detail": str(detail),
    })


# ---------------------------------------------------------------------------
# Core journey sequence
# ---------------------------------------------------------------------------

def run_journey_sequence(
    *,
    game_host: str,
    game_port: int,
    studio_host: str,
    studio_port: int,
    tick_fn: Optional[Callable[[int], None]],
) -> dict[str, Any]:
    """Execute the 12-step unified product journey.

    Returns a summary dict with steps, cross_system_evidence, and ok.
    """
    steps: list[dict[str, Any]] = []
    player_id = ""
    village_id = ""
    spawn_x = 0
    spawn_y = 0
    order_id = ""
    featured_template = ""
    export_ok = False
    order_created = False

    # ── Step 01: game_health ──────────────────────────────────────────────
    ok1, _ = _record_http(
        steps, name="game_health",
        host=game_host, port=game_port,
        method="GET", path="/api/health", expected_status=200,
    )
    if not ok1:
        raise RuntimeError("game_health failed; Game API server not usable")

    # ── Step 02: studio_health ────────────────────────────────────────────
    ok2, _ = _record_http(
        steps, name="studio_health",
        host=studio_host, port=studio_port,
        method="GET", path="/health", expected_status=200,
    )
    if not ok2:
        raise RuntimeError("studio_health failed; Studio server not usable")

    # ── Step 03: game_new_player ──────────────────────────────────────────
    ok3, beta = _record_http(
        steps, name="game_new_player",
        host=game_host, port=game_port,
        method="POST", path="/api/game/beta/start", expected_status=200,
        body={"client": "unified_journey_v1", "scan_radius": _SCAN_RADIUS, "version": "v604"},
    )
    if ok3 and isinstance(beta, dict) and beta.get("ok") is True:
        player_id = str(beta.get("player_id") or "")
        village_id = str(beta.get("village_id") or "")
        spawn_raw = beta.get("spawn") if isinstance(beta.get("spawn"), dict) else {}
        spawn_x = int((spawn_raw or {}).get("x") or 0)
        spawn_y = int((spawn_raw or {}).get("y") or 0)
    else:
        steps[-1]["step_status"] = "fail"
        steps[-1]["detail"] = f"beta/start returned ok!=True: {beta!r}"

    # ── Step 04: game_tick_register ───────────────────────────────────────
    _record_tick(steps, name="game_tick_register", tick_fn=tick_fn, n=1)

    # ── Step 05: game_profile ─────────────────────────────────────────────
    if player_id:
        ok5, prof = _record_http(
            steps, name="game_profile",
            host=game_host, port=game_port,
            method="GET", path=f"/api/game/profile?player_id={player_id}",
            expected_status=200,
        )
        if ok5 and isinstance(prof, dict) and prof.get("village_id"):
            village_id = str(prof.get("village_id") or village_id)
    else:
        _record_skipped(steps, "game_profile")

    # ── Step 06: game_map_scan ────────────────────────────────────────────
    if player_id:
        _record_http(
            steps, name="game_map_scan",
            host=game_host, port=game_port,
            method="GET",
            path=f"/api/game/map?cx={spawn_x}&cy={spawn_y}&r={_SCAN_RADIUS}&player_id={player_id}",
            expected_status=200,
        )
    else:
        _record_skipped(steps, "game_map_scan")

    # ── Step 07: game_export ──────────────────────────────────────────────
    ok7, exp = _record_http(
        steps, name="game_export",
        host=game_host, port=game_port,
        method="GET", path="/api/game/export?stage=MVP_READY&latest=1",
        expected_status=200, timeout_seconds=15,
    )
    export_ok = ok7 and isinstance(exp, dict) and exp.get("ok") is not False

    # ── Step 08: studio_catalog ───────────────────────────────────────────
    ok8, catalog = _record_http(
        steps, name="studio_catalog",
        host=studio_host, port=studio_port,
        method="GET", path="/catalog", expected_status=200,
    )
    if ok8 and isinstance(catalog, dict):
        featured_template = str(catalog.get("featured_template_id") or "")
        if not featured_template:
            templates = catalog.get("templates") or []
            if templates and isinstance(templates, list):
                featured_template = str(templates[0].get("template_id") or "")

    # ── Step 09: studio_order_create ─────────────────────────────────────
    if ok8 and featured_template:
        ok9, order_resp = _record_http(
            steps, name="studio_order_create",
            host=studio_host, port=studio_port,
            method="POST", path="/studio/order/create", expected_status=200,
            body={"template_id": featured_template, "options": {}},
        )
        if ok9 and isinstance(order_resp, dict):
            order_id = str(order_resp.get("order_id") or "")
            order_created = bool(order_id)
    else:
        _record_skipped(steps, "studio_order_create")

    # ── Step 10: studio_orders_status ────────────────────────────────────
    if ok8:
        ok10, ord_st = _record_http(
            steps, name="studio_orders_status",
            host=studio_host, port=studio_port,
            method="GET", path="/studio/orders/status", expected_status=200,
        )
    else:
        _record_skipped(steps, "studio_orders_status")
        ok10 = False
        ord_st = {}

    # ── Step 11: studio_order_verify ─────────────────────────────────────
    if order_created and ok10 and isinstance(ord_st, dict):
        orders_raw = ord_st.get("orders_status") or {}
        if isinstance(orders_raw, dict):
            found_order = order_id in orders_raw
        elif isinstance(orders_raw, list):
            found_order = any(
                isinstance(o, dict) and o.get("order_id") == order_id
                for o in orders_raw
            )
        else:
            found_order = False
        _record_synthetic(
            steps, "studio_order_verify",
            ok=found_order,
            detail=(
                f"order_id={order_id!r} found in orders_status"
                if found_order else
                f"order_id={order_id!r} NOT found in orders_status"
            ),
        )
    elif order_id and not ok10:
        _record_skipped(steps, "studio_order_verify")
    else:
        _record_synthetic(
            steps, "studio_order_verify",
            ok=False,
            detail="order_create step did not produce an order_id",
        )

    # ── Step 12: journey_proof ────────────────────────────────────────────
    proof_ok = export_ok and order_created
    _record_synthetic(
        steps, "journey_proof",
        ok=proof_ok,
        detail=(
            f"game_export={export_ok}, studio_order_created={order_created}, "
            f"player_id={player_id!r}, order_id={order_id!r}"
        ),
    )

    failed = [s["name"] for s in steps if s.get("step_status") == "fail"]
    overall_ok = len(failed) == 0

    return {
        "schema": _CONTRACT_SCHEMA,
        "ok": overall_ok,
        "player_id": player_id,
        "village_id": village_id,
        "spawn": {"x": spawn_x, "y": spawn_y},
        "order_id": order_id,
        "featured_template": featured_template,
        "cross_system_evidence": {
            "game_export_ok": export_ok,
            "studio_order_created": order_created,
            "player_id": player_id,
            "order_id": order_id,
        },
        "steps": steps,
        "failed_steps": failed,
        "notes": [
            "game_tick_register uses in-process runner in local mode.",
            "studio_order_verify checks order_id appears in /studio/orders/status.",
            "journey_proof is ok only when game_export + studio_order_create both succeed.",
        ],
    }


# ---------------------------------------------------------------------------
# Local server runner
# ---------------------------------------------------------------------------

def _start_studio_server(workdir: Path) -> tuple[HTTPServer, int]:
    import studio.http_api as _studio_mod

    class _ReuseHTTPServer(HTTPServer):
        allow_reuse_address = REUSE_ADDRESS

        def server_bind(self):
            bind_socket_exclusively(self.socket)
            HTTPServer.server_bind(self)

    httpd = _ReuseHTTPServer(("127.0.0.1", 0), _studio_mod.Handler)
    httpd.workdir = str(workdir)  # type: ignore[attr-defined]
    httpd.ui_root = os.path.join(os.path.dirname(_studio_mod.__file__), "ui")  # type: ignore[attr-defined]
    port = int(httpd.server_address[1])
    return httpd, port


def run_local_journey(
    *,
    game_workdir: Path,
    studio_workdir: Path,
    report_path: Path,
    reset_workdirs: bool = False,
) -> dict[str, Any]:
    """Start ephemeral Game API + Studio servers and run the journey."""
    from game.mvp.tick_runner import run_tick as _run_tick

    if reset_workdirs:
        if game_workdir.exists():
            shutil.rmtree(game_workdir)
        if studio_workdir.exists():
            shutil.rmtree(studio_workdir)

    game_workdir.mkdir(parents=True, exist_ok=True)
    studio_workdir.mkdir(parents=True, exist_ok=True)

    if not (game_workdir / "world.json").exists():
        init_workdir(str(game_workdir), seed=_SEED, season_length_ticks=1000)
        (game_workdir / "world_config.json").write_text(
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
            _run_tick(str(game_workdir), contract_path)

    # Start Game API server
    game_cfg = _ServerConfig(workdir=str(game_workdir), web_root=None)
    game_httpd, game_port = create_server(game_cfg, host="127.0.0.1", port=0)
    game_thread = threading.Thread(target=game_httpd.serve_forever, daemon=True)
    game_thread.start()

    # Start Studio server
    studio_httpd, studio_port = _start_studio_server(studio_workdir)
    studio_thread = threading.Thread(target=studio_httpd.serve_forever, daemon=True)
    studio_thread.start()

    try:
        _probe_game_ready("127.0.0.1", game_port)
        _probe_studio_ready("127.0.0.1", studio_port)
        doc = run_journey_sequence(
            game_host="127.0.0.1",
            game_port=game_port,
            studio_host="127.0.0.1",
            studio_port=studio_port,
            tick_fn=_tick,
        )
    finally:
        game_httpd.shutdown()
        game_httpd.server_close()
        game_thread.join(timeout=2.0)
        studio_httpd.shutdown()
        studio_httpd.server_close()
        studio_thread.join(timeout=2.0)

    _write_report(report_path, doc)
    return doc


def run_external_journey(
    *,
    game_base_url: str,
    studio_base_url: str,
    report_path: Path,
) -> dict[str, Any]:
    """Probe existing Game API + Studio servers; tick steps recorded as blocked."""
    from urllib.parse import urlsplit

    def _parse(url: str) -> tuple[str, int]:
        p = urlsplit(url)
        if not p.hostname or not p.port:
            raise ValueError(f"URL must include host and port: {url!r}")
        return str(p.hostname), int(p.port)

    game_host, game_port = _parse(game_base_url)
    studio_host, studio_port = _parse(studio_base_url)

    _probe_game_ready(game_host, game_port)
    _probe_studio_ready(studio_host, studio_port)

    doc = run_journey_sequence(
        game_host=game_host,
        game_port=game_port,
        studio_host=studio_host,
        studio_port=studio_port,
        tick_fn=None,
    )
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
        description="Aurion Unified Product Journey Contract v1"
    )
    parser.add_argument(
        "--game-url", default="",
        help="Game API base URL (e.g. http://localhost:8080). Enables external mode.",
    )
    parser.add_argument(
        "--studio-url", default="",
        help="Studio base URL (e.g. http://localhost:8081). Enables external mode.",
    )
    parser.add_argument(
        "--game-workdir",
        default=str(ROOT / "tmp" / "unified_journey_game"),
    )
    parser.add_argument(
        "--studio-workdir",
        default=str(ROOT / "tmp" / "unified_journey_studio"),
    )
    parser.add_argument(
        "--report",
        default=str(ROOT / "reports" / "unified_product_journey_contract_v1.json"),
    )
    parser.add_argument("--reset-workdirs", action="store_true")
    args = parser.parse_args(argv)

    report_path = guard_repo_write(Path(str(args.report)).resolve())

    try:
        game_url = str(args.game_url).strip()
        studio_url = str(args.studio_url).strip()

        if game_url and studio_url:
            doc = run_external_journey(
                game_base_url=game_url.rstrip("/"),
                studio_base_url=studio_url.rstrip("/"),
                report_path=report_path,
            )
        else:
            game_wd = guard_repo_write(Path(str(args.game_workdir)).resolve())
            studio_wd = guard_repo_write(Path(str(args.studio_workdir)).resolve())
            doc = run_local_journey(
                game_workdir=game_wd,
                studio_workdir=studio_wd,
                report_path=report_path,
                reset_workdirs=bool(args.reset_workdirs),
            )

        print(f"[JOURNEY] report={report_path}")
        print(f"[JOURNEY] ok={doc['ok']}  player_id={doc.get('player_id')!r}  order_id={doc.get('order_id')!r}")

        failed = doc.get("failed_steps") or []
        if failed:
            print(f"[JOURNEY] FAILED steps: {failed}")
            return 1
        return 0

    except (
        OSError, ValueError, TypeError, KeyError,
        RuntimeError, AssertionError,
        http.client.HTTPException, json.JSONDecodeError,
    ) as exc:
        print(f"[JOURNEY] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
