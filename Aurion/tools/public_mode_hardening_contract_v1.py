"""Aurion Public Mode Hardening Contract v1 (Online Baseline).

Public mode is a contract, not just an env flag. With AURION_PUBLIC_MODE=1 and an
AURION_OPS_API_KEY set, the running Game service must:

  1. report public_mode=true + ops_key_configured=true on /api/health?v=1
  2. reject an ops endpoint with NO key (403)
  3. reject an ops endpoint with a WRONG key (403)
  4. accept an ops endpoint with the CORRECT key (200)
  5. still serve the public game surface (beta/start works for real players)

Sets the env for the duration of the contract and restores it in a finally
block so it never leaks into other tests.
"""

from __future__ import annotations

import os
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

_OPS_PATH = "/api/ops/outbox_since?cursor=0&limit=5"
_TEST_KEY = "aurion_ops_test_key_0123456789abcdef"


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    init_workdir(str(workdir), seed=1, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    saved = {k: os.environ.get(k) for k in ("AURION_PUBLIC_MODE", "AURION_OPS_API_KEY")}
    os.environ["AURION_PUBLIC_MODE"] = "1"
    os.environ["AURION_OPS_API_KEY"] = _TEST_KEY

    try:
        with start_game_api_server(workdir=str(workdir)) as (httpd, port):
            sth, health, _ = http_json("127.0.0.1", port, "GET", "/api/health?v=1")
            pub = isinstance(health, dict) and health.get("public_mode") is True
            keycfg = isinstance(health, dict) and health.get("ops_key_configured") is True
            checks.append(_chk("health_reports_public_mode", sth == 200 and pub,
                                f"public_mode={health.get('public_mode') if isinstance(health, dict) else health}"))
            checks.append(_chk("health_reports_ops_key_configured", keycfg,
                                f"ops_key_configured={health.get('ops_key_configured') if isinstance(health, dict) else None}"))

            st1, r1, _ = http_json("127.0.0.1", port, "GET", _OPS_PATH)
            checks.append(_chk("ops_blocked_without_key", st1 in (401, 403),
                                f"st={st1} err={r1.get('error') if isinstance(r1, dict) else r1}"))

            st2, _, _ = http_json("127.0.0.1", port, "GET", _OPS_PATH,
                                  headers={"X-Aurion-API-Key": "wrong_key"})
            checks.append(_chk("ops_blocked_with_wrong_key", st2 in (401, 403), f"st={st2}"))

            st3, _, _ = http_json("127.0.0.1", port, "GET", _OPS_PATH,
                                  headers={"X-Aurion-API-Key": _TEST_KEY})
            checks.append(_chk("ops_allowed_with_correct_key", st3 == 200, f"st={st3}"))

            # public game surface still works for a real player
            st4, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
                "client": "pub_mode", "scan_radius": 2, "version": "v_pub", "player_id": "pub_mode",
            })
            checks.append(_chk("public_game_surface_works", st4 == 200 and isinstance(beta, dict)
                                and bool(beta.get("village_id")), f"st={st4}"))
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "public_mode_hardening_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "public_mode").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "public_mode_hardening.json").resolve()),
    )
    print(f"[public_mode] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
