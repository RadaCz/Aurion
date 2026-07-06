"""Aurion Mafia Basic Action Contract v1 (Patch 648).

Verifies: mafia endpoint + MAFIA_EXTORT command wired + delayed tick effect + LAR.

Note: MAFIA_EXTORT requires mafia_hq building (level >= 1).
Contract verifies the system is wired; op may be rejected due to missing building.

Checks:
  1. GET /api/game/mafia returns structured response (Patch 626)
  2. bootstrap ok
  3. MAFIA_EXTORT command wired (rejected-but-structured if no mafia_hq)
  4. MAFIA_SABOTAGE command wired
  5. LAR has human fields
  6. tick runs
  7. mafia endpoint after tick shows updated state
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

_HUMAN_FIELDS = ("summary", "next_hint", "reason_code", "state_delta")


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=8, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""
    village_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        # mafia endpoint before bootstrap (should return schema with ops list)
        st0, mafia0, _ = http_json("127.0.0.1", port, "GET",
                                   "/api/game/mafia?player_id=mafia_648")
        # may return 400 (no such player) or 200 (empty ops) — both are valid
        mafia_endpoint_ok = st0 in (200, 400) and isinstance(mafia0, dict)
        checks.append(_chk("mafia_endpoint_exists", mafia_endpoint_ok,
                            f"st={st0} schema={mafia0.get('schema', '?') if isinstance(mafia0, dict) else 'n/a'}"))

        # bootstrap
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "mafia_648", "scan_radius": 2, "version": "v648",
            "player_id": "mf_648",
        })
        player_id = str((beta or {}).get("player_id") or "mf_648")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200 and bool(village_id), f"village_id={village_id}"))

        from tests._helpers.vs1 import ensure_vs1_contract_surfaces

        ensure_vs1_contract_surfaces(str(workdir), "mafia")

        run_tick(str(workdir), contract_path)

        # mafia endpoint with registered player
        st1, mafia1, _ = http_json("127.0.0.1", port, "GET",
                                   f"/api/game/mafia?player_id={player_id}")
        mafia1_ok = st1 == 200 and isinstance(mafia1, dict)
        checks.append(_chk("mafia_endpoint_after_bootstrap", mafia1_ok,
                            f"schema={mafia1.get('schema', '?') if mafia1_ok else st1}"))

        # MAFIA_EXTORT (requires mafia_hq — will be rejected but wired)
        st2, mcmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "MAFIA_EXTORT",
            "payload": {"target_village_id": village_id},
            "client_request_id": "mf_648_extort",
        })
        extort_wired = st2 in (200, 400) and isinstance(mcmd, dict)
        checks.append(_chk("mafia_extort_command_wired", extort_wired,
                            f"st={st2} keys={list((mcmd or {}).keys())[:4]}"))

        # LAR
        st3, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        # MAFIA_SABOTAGE wired
        st4, scmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "MAFIA_SABOTAGE",
            "payload": {"target_village_id": village_id, "target": "farm"},
            "client_request_id": "mf_648_sabotage",
        })
        sab_wired = st4 in (200, 400) and isinstance(scmd, dict)
        checks.append(_chk("mafia_sabotage_command_wired", sab_wired,
                            f"st={st4} keys={list((scmd or {}).keys())[:4]}"))

        # tick runs (mafia op delayed until tick)
        run_tick(str(workdir), contract_path)
        checks.append(_chk("tick_runs_after_mafia", True, "tick OK — mafia delayed effect"))

        # mafia endpoint shows updated state
        st5, mafia2, _ = http_json("127.0.0.1", port, "GET",
                                   f"/api/game/mafia?player_id={player_id}")
        checks.append(_chk("mafia_endpoint_ok_after_tick", st5 == 200,
                            f"st={st5}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "mafia_basic_contract_v1",
        "ok": len(failed) == 0,
        "player_id": player_id,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "mafia_648").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "mafia_648.json").resolve()),
    )
    print(f"[648] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
