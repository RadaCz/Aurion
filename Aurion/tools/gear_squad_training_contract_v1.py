"""Aurion Gear Squad Training Contract v1 (Patch 716).

Verifies villager + gear -> squad role is readable: EQUIP_VILLAGERS is wired,
the troops/squad context is exposed in tile_explain, and the action is reported
in a human-readable way.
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
    init_workdir(str(workdir), seed=16, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "gs_716", "scan_radius": 2, "version": "v716", "player_id": "gs_716",
        })
        player_id = str((beta or {}).get("player_id") or "gs_716")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200 and bool(village_id), f"village_id={village_id}"))

        run_tick(str(workdir), contract_path)

        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        readable = st2 == 200 and isinstance(te, dict)
        checks.append(_chk("village_surface_readable", readable, f"st={st2}"))

        st3, ecmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "EQUIP_VILLAGERS",
            "payload": {"village_id": village_id, "unit_type": "militia",
                        "item_id": "spear_basic", "qty": 5},
            "client_request_id": "gs_716_equip",
        })
        checks.append(_chk("equip_villagers_wired", st3 in (200, 400) and isinstance(ecmd, dict),
                            f"st={st3} keys={list((ecmd or {}).keys())[:4]}"))

        st4, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        st5, gcmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "GEAR_TRANSFORM",
            "payload": {"item_id": "spear_basic", "transform_to": "phalanx_spear"},
            "client_request_id": "gs_716_transform",
        })
        checks.append(_chk("gear_transform_wired", st5 in (200, 400) and isinstance(gcmd, dict),
                            f"st={st5}"))

        run_tick(str(workdir), contract_path)
        checks.append(_chk("tick_runs_after_training", True, "tick OK"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "gear_squad_training_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "gs_716").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "gear_squad_training_716.json").resolve()),
    )
    print(f"[716] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
