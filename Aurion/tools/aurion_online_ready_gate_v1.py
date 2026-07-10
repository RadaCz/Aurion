"""Aurion Online Ready Gate v1 (Online Operating Baseline).

The verdict that matters once the product is built: not "pytest passed" but
"Aurion runs online". Aggregates the operating-baseline proofs:

  1. single-domain routing config is complete (Caddyfile: /, /game, /studio, proofs)
  2. public mode is a hard contract (ops auth blocks without a key)
  3. runtime data lives outside the repo (workdir + deploy config)
  4. a live URL smoke passes against running Game + Studio services
  5. the deploy artifacts exist (Caddyfile, env template, systemd unit, README, compose)

Verdict: AURION_ONLINE_READY / AURION_ONLINE_NOT_READY.

This starts local Game + Studio services for the smoke. For a real deployment,
run tools/aurion_online_smoke_v1.py against the public domain instead.
"""

from __future__ import annotations

import os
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

_DEPLOY_ARTIFACTS = {
    "caddyfile": ROOT / "deploy" / "linux" / "Caddyfile",
    "env_template": ROOT / "deploy" / ".env.production",
    "systemd_game": ROOT / "deploy" / "linux" / "systemd" / "aurion-game.service",
    "public_deploy_readme": ROOT / "deploy" / "linux" / "README_PUBLIC_DEPLOY.md",
    "compose_prod": ROOT / "docker-compose.prod.yml",
}


def _step(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


class _Reuse(HTTPServer):
    allow_reuse_address = REUSE_ADDRESS

    def server_bind(self):
        bind_socket_exclusively(self.socket)
        HTTPServer.server_bind(self)


def _run_live_smoke(workdir: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir
    from tests._helpers.game_api_server import start_game_api_server
    from tools.aurion_online_smoke_v1 import run_smoke
    import studio.http_api as smod

    gwd = workdir / "game"
    swd = workdir / "studio"
    for d in (gwd, swd):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=1000)

    studio_httpd = _Reuse(("127.0.0.1", 0), smod.Handler)
    studio_httpd.workdir = str(swd)  # type: ignore[attr-defined]
    studio_httpd.ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    sport = int(studio_httpd.server_address[1])
    st = threading.Thread(target=studio_httpd.serve_forever, daemon=True)
    st.start()
    try:
        with start_game_api_server(workdir=str(gwd)) as (_g, gport):
            return run_smoke(
                game_base=f"http://127.0.0.1:{gport}",
                studio_base=f"http://127.0.0.1:{sport}",
                report_path=workdir / "smoke.json",
            )
    finally:
        studio_httpd.shutdown()
        studio_httpd.server_close()


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []

    try:
        from tools.single_domain_routing_contract_v1 import run_contract as routing
        r = routing(report_path=workdir / "routing.json")
        steps.append(_step("single_domain_routing", bool(r.get("ok")), str(r.get("failed_checks") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("single_domain_routing", False, str(e)))

    try:
        from tools.public_mode_hardening_contract_v1 import run_contract as pubmode
        p = pubmode(workdir=workdir / "pubmode", report_path=workdir / "pubmode.json")
        steps.append(_step("public_mode_hardening", bool(p.get("ok")), str(p.get("failed_checks") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("public_mode_hardening", False, str(e)))

    try:
        from tools.runtime_path_separation_contract_v1 import run_contract as rps
        rp = rps(workdir=workdir / "rps", report_path=workdir / "rps.json")
        steps.append(_step("runtime_path_separation", bool(rp.get("ok")), str(rp.get("failed_checks") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("runtime_path_separation", False, str(e)))

    try:
        smoke = _run_live_smoke(workdir / "smoke_run")
        steps.append(_step("online_url_smoke", bool(smoke.get("ok")),
                           f"{smoke.get('verdict')} failed={smoke.get('failed_checks')}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("online_url_smoke", False, str(e)))

    for slug, path in _DEPLOY_ARTIFACTS.items():
        steps.append(_step(f"deploy_artifact_{slug}", path.exists(),
                           "present" if path.exists() else "MISSING"))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "aurion_online_ready_gate_v1",
        "ok": all_ok,
        "verdict": "AURION_ONLINE_READY" if all_ok else "AURION_ONLINE_NOT_READY",
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_steps": failed,
        "steps": steps,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*56}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']})", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*56}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "online_ready"))
    p.add_argument("--report", default=str(ROOT / "reports" / "aurion_online_ready.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
