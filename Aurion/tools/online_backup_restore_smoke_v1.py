"""Online backup / restore smoke (Online Operating Baseline, BLOK 9).

Restart persistence proves "stop+start keeps data". Backup/restore proves the
harder thing: if data is copied elsewhere and the system is brought up over the
COPY, the player's world and the customer's order are still there.

  1. create a Game player (+ build) and a Studio order in src workdirs
  2. back up game_work + studio_work (excluding cache/pyc/log junk)
  3. restore the backup into a DIFFERENT directory
  4. start Game + Studio over the RESTORED data
  5. verify the player and the order still exist

Verdict: ONLINE_BACKUP_RESTORE_SMOKE_PASS / _FAIL.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
from http.server import HTTPServer
from pathlib import Path
from typing import Any, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively

_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.log", "tmp", "logs")


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


class _Reuse(HTTPServer):
    allow_reuse_address = REUSE_ADDRESS

    def server_bind(self):
        bind_socket_exclusively(self.socket)
        HTTPServer.server_bind(self)


def _studio_server(workdir: Path) -> Tuple[Any, int]:
    import studio.http_api as smod
    httpd = _Reuse(("127.0.0.1", 0), smod.Handler)
    httpd.workdir = str(workdir)  # type: ignore[attr-defined]
    httpd.ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    port = int(httpd.server_address[1])
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    from game.mvp.tick_runner import init_workdir
    from tests._helpers.game_api_server import start_game_api_server
    from tests._helpers.http_client import http_json

    workdir.mkdir(parents=True, exist_ok=True)
    src, backup, restore = workdir / "src", workdir / "backup", workdir / "restore"
    for d in (src, backup, restore):
        if d.exists():
            shutil.rmtree(d)
    sg, ss = src / "game_work", src / "studio_work"
    sg.mkdir(parents=True, exist_ok=True)
    ss.mkdir(parents=True, exist_ok=True)
    init_workdir(str(sg), seed=1, season_length_ticks=1000)

    # 1. create state
    pid = ""
    with start_game_api_server(workdir=str(sg)) as (_h, port):
        _, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "backup", "scan_radius": 2, "version": "v_backup", "player_id": "backup_player",
        })
        pid = str((beta or {}).get("player_id") or "")
        vid = str((beta or {}).get("village_id") or "")
        if pid and vid:
            http_json("127.0.0.1", port, "POST", "/api/game/command", body={
                "player_id": pid, "type": "VILLAGE_BUILD_START",
                "payload": {"village_id": vid, "building": "farm"}, "client_request_id": "backup_b",
            })

    oid = ""
    sh, sport = _studio_server(ss)
    try:
        _, cat, _ = http_json("127.0.0.1", sport, "GET", "/catalog")
        featured = str((cat or {}).get("featured_template_id") or "") if isinstance(cat, dict) else ""
        if featured:
            _, order, _ = http_json("127.0.0.1", sport, "POST", "/studio/order/create",
                                    body={"template_id": featured, "options": {}})
            oid = str((order or {}).get("order_id") or "") if isinstance(order, dict) else ""
    finally:
        sh.shutdown()
        sh.server_close()

    # 2. backup (excluding junk) ; 3. restore into a different directory
    for name in ("game_work", "studio_work"):
        shutil.copytree(src / name, backup / name, ignore=_IGNORE)
    for name in ("game_work", "studio_work"):
        shutil.copytree(backup / name, restore / name)

    checks: list[dict[str, Any]] = []
    junk = [p for p in sorted(backup.rglob("*"), key=lambda x: x.as_posix())
            if p.is_file() and (p.suffix in (".pyc", ".pyo", ".log") or "__pycache__" in p.parts)]
    checks.append(_chk("backup_excludes_cache", len(junk) == 0, f"{len(junk)} junk files in backup"))

    # 5. verify state over the RESTORED data
    with start_game_api_server(workdir=str(restore / "game_work")) as (_h2, port2):
        st, prof, _ = http_json("127.0.0.1", port2, "GET", f"/api/game/profile?player_id={pid}")
    checks.append(_chk("game_player_survives_restore",
                       bool(pid) and st == 200 and isinstance(prof, dict) and bool(prof),
                       f"st={st} player={pid}"))

    sh2, sport2 = _studio_server(restore / "studio_work")
    try:
        st2, allst, _ = http_json("127.0.0.1", sport2, "GET", "/studio/orders/status")
    finally:
        sh2.shutdown()
        sh2.server_close()
    listed = bool(oid) and oid in str(allst)
    checks.append(_chk("studio_order_survives_restore",
                       bool(oid) and st2 == 200 and listed, f"st={st2} order={oid} listed={listed}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "online_backup_restore_smoke_v1",
        "ok": len(failed) == 0,
        "verdict": "ONLINE_BACKUP_RESTORE_SMOKE_PASS" if not failed else "ONLINE_BACKUP_RESTORE_SMOKE_FAIL",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "backup_restore").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "online_backup_restore_smoke.json").resolve()),
    )
    sys.exit(0 if out["ok"] else 1)
