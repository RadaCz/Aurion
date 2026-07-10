"""Online restart persistence contract (Online Operating Baseline, BLOK 8).

A server restart (systemd) must NOT lose the player's world or the customer's
order. This proves it WITHOUT a VPS: write state, stop the process, start a FRESH
process against the SAME external workdir, and read the state back.

  Game:   beta/start (+ a build command) -> restart -> profile still there
  Studio: create order                    -> restart -> order status still there

Verdict: ONLINE_RESTART_PERSISTENCE_PASS / _FAIL.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
from http.server import HTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


class _Reuse(HTTPServer):
    allow_reuse_address = REUSE_ADDRESS

    def server_bind(self):
        bind_socket_exclusively(self.socket)
        HTTPServer.server_bind(self)


def _game_checks(gwd: Path) -> list[dict[str, Any]]:
    from game.mvp.tick_runner import init_workdir
    from tests._helpers.game_api_server import start_game_api_server
    from tests._helpers.http_client import http_json

    if gwd.exists():
        shutil.rmtree(gwd)
    gwd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=1000)

    pid = ""
    # boot 1: create a player + village and start a build
    with start_game_api_server(workdir=str(gwd)) as (_h, port):
        _, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "restart", "scan_radius": 2, "version": "v_restart", "player_id": "restart_player",
        })
        pid = str((beta or {}).get("player_id") or "")
        vid = str((beta or {}).get("village_id") or "")
        if pid and vid:
            http_json("127.0.0.1", port, "POST", "/api/game/command", body={
                "player_id": pid, "type": "VILLAGE_BUILD_START",
                "payload": {"village_id": vid, "building": "farm"}, "client_request_id": "restart_b",
            })

    # boot 2: a FRESH process against the SAME workdir
    with start_game_api_server(workdir=str(gwd)) as (_h2, port2):
        st, prof, _ = http_json("127.0.0.1", port2, "GET", f"/api/game/profile?player_id={pid}")

    ok = bool(pid) and st == 200 and isinstance(prof, dict) and bool(prof)
    return [_chk("game_player_survives_restart", ok, f"st={st} player={pid}")]


def _studio_checks(swd: Path) -> list[dict[str, Any]]:
    from tests._helpers.http_client import http_json
    import studio.http_api as smod

    if swd.exists():
        shutil.rmtree(swd)
    swd.mkdir(parents=True, exist_ok=True)
    ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")

    def _boot() -> tuple[Any, int, threading.Thread]:
        httpd = _Reuse(("127.0.0.1", 0), smod.Handler)
        httpd.workdir = str(swd)  # type: ignore[attr-defined]
        httpd.ui_root = ui_root  # type: ignore[attr-defined]
        port = int(httpd.server_address[1])
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        return httpd, port, th

    oid = ""
    httpd1, sport1, _t1 = _boot()
    try:
        _, cat, _ = http_json("127.0.0.1", sport1, "GET", "/catalog")
        featured = str((cat or {}).get("featured_template_id") or "") if isinstance(cat, dict) else ""
        if featured:
            _, order, _ = http_json("127.0.0.1", sport1, "POST", "/studio/order/create",
                                    body={"template_id": featured, "options": {}})
            oid = str((order or {}).get("order_id") or "") if isinstance(order, dict) else ""
    finally:
        httpd1.shutdown()
        httpd1.server_close()

    httpd2, sport2, _t2 = _boot()
    try:
        st, status, _ = http_json("127.0.0.1", sport2, "GET", "/studio/orders/status")
    finally:
        httpd2.shutdown()
        httpd2.server_close()

    listed = bool(oid) and oid in str(status)
    ok = bool(oid) and st == 200 and listed
    return [_chk("studio_order_survives_restart", ok, f"st={st} order={oid} listed={listed}")]


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    checks: list[dict[str, Any]] = []
    checks.extend(_game_checks(workdir / "game_work"))
    checks.extend(_studio_checks(workdir / "studio_work"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "online_restart_persistence_v1",
        "ok": len(failed) == 0,
        "verdict": "ONLINE_RESTART_PERSISTENCE_PASS" if not failed else "ONLINE_RESTART_PERSISTENCE_FAIL",
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    for c in checks:
        print(f"  [{c['name']}] {'OK' if c['ok'] else 'FAIL'} {c['detail']}", flush=True)
    print(f"  {doc['verdict']}", flush=True)
    return doc


if __name__ == "__main__":
    out = run_contract(
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "restart_persistence").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "online_restart_persistence.json").resolve()),
    )
    sys.exit(0 if out["ok"] else 1)
