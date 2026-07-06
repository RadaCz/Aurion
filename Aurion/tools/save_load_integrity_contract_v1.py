"""Aurion Game Save/Load Integrity Contract v1 (Patch 727).

The engine is file-based: the workdir IS the save. This verifies a player's
state survives a server restart over the same workdir:
  1. session A: bootstrap a player, run an action + tick
  2. session A closes
  3. session B: open the SAME workdir, the player profile + village are still
     there and tile_explain is readable

No engine change — exercises the existing persistence.
"""

from __future__ import annotations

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


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=27, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""
    village_id = ""

    # --- session A ---
    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "sl_727", "scan_radius": 2, "version": "v727", "player_id": "sl_727",
        })
        player_id = str((beta or {}).get("player_id") or "sl_727")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("session_a_bootstrap", st == 200 and bool(village_id),
                            f"player_id={player_id} village_id={village_id}"))

        run_tick(str(workdir), contract_path)
        http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "VILLAGE_BUILD_START",
            "payload": {"village_id": village_id, "building": "farm"},
            "client_request_id": "sl_727_build",
        })
        run_tick(str(workdir), contract_path)

        st2, prof_a, _ = http_json("127.0.0.1", port, "GET",
                                   f"/api/game/profile?player_id={player_id}")
        checks.append(_chk("session_a_profile_readable", st2 == 200 and isinstance(prof_a, dict),
                            f"st={st2}"))

    # --- session B over the SAME workdir (server restarted) ---
    with start_game_api_server(workdir=str(workdir)) as (httpd2, port2):
        st3, prof_b, _ = http_json("127.0.0.1", port2, "GET",
                                   f"/api/game/profile?player_id={player_id}")
        prof_persisted = st3 == 200 and isinstance(prof_b, dict) and \
            str(prof_b.get("village_id") or "") == village_id
        checks.append(_chk("profile_persists_after_restart", prof_persisted,
                            f"st={st3} village_id={prof_b.get('village_id') if isinstance(prof_b, dict) else None}"))

        st4, te, _ = http_json("127.0.0.1", port2, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        hint = (te or {}).get("village_state_hint") or {}
        prod = (hint.get("production") or {}).get("current") or {}
        state_readable = st4 == 200 and isinstance(prod, dict) and len(prod) >= 1
        checks.append(_chk("village_state_readable_after_restart", state_readable,
                            f"st={st4} resources={sorted(prod.keys())}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "save_load_integrity_contract_v1",
        "ok": len(failed) == 0,
        "player_id": player_id,
        "village_id": village_id,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "sl_727").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "save_load_integrity_727.json").resolve()),
    )
    print(f"[727] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
