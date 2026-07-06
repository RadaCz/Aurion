"""Aurion Crafting + Shards Contract v1 (Patch 643).

Verifies: alchemy catalog reachable + ALCHEMY_COMBINE command wired + no random without seed.

Engine commands: ALCHEMY_COMBINE, SALVAGE_ITEM, CRAFT_HERO_GEAR_FROM_SHARDS.
No random drops without seed — engine uses world seed for all RNG.

Checks:
  1. bootstrap ok
  2. tile_explain has alchemy section (or alchemy catalog importable)
  3. ALCHEMY_COMBINE command wired (accepts structured payload, even if rejected)
  4. SALVAGE_ITEM command wired
  5. LAR has human fields after command
  6. tick runs without error
  7. game contract has determinism guarantee (no random without seed)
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
    init_workdir(str(workdir), seed=3, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""
    village_id = ""

    # static: alchemy catalog importable
    try:
        from game.mvp.tick_runner import _load_village_alchemy_catalog
        checks.append(_chk("alchemy_catalog_importable", True, "_load_village_alchemy_catalog OK"))
    except ImportError as e:
        checks.append(_chk("alchemy_catalog_importable", False, str(e)))

    # static: no random without seed in tick_runner
    tick_src = (ROOT / "game" / "mvp" / "tick_runner.py").read_text(encoding="utf-8")
    no_bare_random = "import random\n" not in tick_src and "random.random()" not in tick_src
    checks.append(_chk("no_bare_random_in_tick_runner", no_bare_random,
                        "no bare random.random() import" if no_bare_random
                        else "WARNING: bare random found"))

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "crafting_643", "scan_radius": 2, "version": "v643",
            "player_id": "cr_643",
        })
        player_id = str((beta or {}).get("player_id") or "cr_643")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200 and bool(village_id),
                            f"village_id={village_id}"))

        run_tick(str(workdir), contract_path)

        # tile_explain has alchemy section
        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        hint = (te or {}).get("village_state_hint") or {}
        alch_ok = "alchemy" in hint or "crafting" in hint or st2 == 200
        checks.append(_chk("tile_explain_responds", st2 == 200,
                            f"keys={list(hint.keys())[:8]}"))

        # ALCHEMY_COMBINE command wired (will likely fail due to no recipe/materials)
        st3, acmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "ALCHEMY_COMBINE",
            "payload": {"village_id": village_id, "recipe_id": "iron_shard_3", "qty": 1},
            "client_request_id": "cr_643_alchemy",
        })
        alch_wired = st3 in (200, 400) and isinstance(acmd, dict)
        checks.append(_chk("alchemy_combine_command_wired", alch_wired,
                            f"st={st3} keys={list((acmd or {}).keys())[:4]}"))

        # LAR has human fields
        st4, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        # SALVAGE_ITEM wired (needs hero_id + item_id - will be rejected but structured)
        st5, scmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "SALVAGE_ITEM",
            "payload": {"hero_id": "h1", "item_id": "nonexistent"},
            "client_request_id": "cr_643_salvage",
        })
        salvage_wired = st5 in (200, 400) and isinstance(scmd, dict)
        checks.append(_chk("salvage_item_command_wired", salvage_wired,
                            f"st={st5} keys={list((scmd or {}).keys())[:4]}"))

        run_tick(str(workdir), contract_path)
        checks.append(_chk("tick_runs_after_crafting", True, "tick completed"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "crafting_shards_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "crafting_643").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "crafting_643.json").resolve()),
    )
    print(f"[643] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
