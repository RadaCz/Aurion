"""Aurion Runtime Path Separation Contract v1 (Online Baseline).

Online runtime data must live OUTSIDE the repo checkout. This verifies:

  Behavioural (the engine writes where it is told):
    1. a server started with an external workdir persists world state there
    2. the player's last-action report lands in that external workdir
    3. that workdir is not inside the repo

  Deploy config (production points the runtime outside the repo):
    4. the systemd game unit uses an external --workdir (/var/lib/... or /opt/...)
    5. the env template sets AURION_WORKDIR + AURION_STUDIO_DATA outside the repo
    6. the production compose file provisions a runtime data volume

No engine change — verifies the existing workdir plumbing + deploy config.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _outside_repo(p: Path) -> bool:
    try:
        p.resolve().relative_to(ROOT)
        return False
    except ValueError:
        return True


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=1, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []

    # the test workdir is itself outside the repo (tmp / _aurion_work_root)
    checks.append(_chk("runtime_workdir_outside_repo", _outside_repo(workdir),
                       f"workdir={workdir}"))

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "rps", "scan_radius": 2, "version": "v_rps", "player_id": "rps",
        })
        pid = str((beta or {}).get("player_id") or "rps")
        vid = str((beta or {}).get("village_id") or "")
        run_tick(str(workdir), contract_path)
        http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": pid, "type": "VILLAGE_BUILD_START",
            "payload": {"village_id": vid, "building": "farm"}, "client_request_id": "rps_b",
        })

        world_in_workdir = (workdir / "world.json").exists()
        checks.append(_chk("world_state_in_external_workdir", world_in_workdir,
                            f"world.json={'present' if world_in_workdir else 'missing'}"))

        lar_files = sorted((workdir / "reports").glob("last_action_*.json")) if (workdir / "reports").exists() else []
        checks.append(_chk("last_action_report_in_external_workdir", len(lar_files) >= 1,
                            f"{len(lar_files)} LAR files in workdir/reports"))

    # deploy config: production runtime is external
    systemd = ROOT / "deploy" / "linux" / "systemd" / "aurion-game.service"
    systemd_ok = False
    systemd_detail = "missing"
    if systemd.exists():
        text = systemd.read_text(encoding="utf-8")
        m = re.search(r"--workdir\s+(\S+)", text)
        wd = m.group(1) if m else ""
        systemd_ok = wd.startswith("/var/") or wd.startswith("/opt/") or wd.startswith("/srv/")
        systemd_detail = f"workdir={wd}"
    checks.append(_chk("systemd_uses_external_workdir", systemd_ok, systemd_detail))

    env_tpl = ROOT / "deploy" / ".env.production"
    env_ok = False
    env_detail = "missing"
    if env_tpl.exists():
        et = env_tpl.read_text(encoding="utf-8")
        env_ok = ("AURION_WORKDIR=/var/" in et or "AURION_WORKDIR=/opt/" in et) and "AURION_STUDIO_DATA=/var/" in et
        env_detail = "AURION_WORKDIR + AURION_STUDIO_DATA under /var" if env_ok else "not external"
    checks.append(_chk("env_template_runtime_external", env_ok, env_detail))

    compose = ROOT / "docker-compose.prod.yml"
    compose_ok = compose.exists() and ("volumes:" in compose.read_text(encoding="utf-8")
                                       or "/var/lib/aurion" in compose.read_text(encoding="utf-8"))
    checks.append(_chk("compose_provisions_runtime_volume", compose_ok,
                       "volumes/var-lib present" if compose_ok else "no runtime volume"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "runtime_path_separation_contract_v1",
        "ok": len(failed) == 0,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "runtime_path").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "runtime_path_separation.json").resolve()),
    )
    print(f"[runtime_path] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
