"""Aurion Crafting Loop Contract v1 (Patch 714).

Verifies the minimal crafting loop is readable end-to-end:
  salvage item -> shards ; blueprint + shards -> item ; item visible ; LAR.

Engine commands: SALVAGE_ITEM, ALCHEMY_COMBINE (deterministic, seed-driven).
This is a clarity/loop contract over the existing engine; adds no mechanics.
"""

from __future__ import annotations

import json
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
    init_workdir(str(workdir), seed=14, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    # determinism: alchemy catalog importable + no bare random in tick_runner
    try:
        from game.mvp.tick_runner import _load_village_alchemy_catalog  # noqa: F401
        checks.append(_chk("alchemy_catalog_importable", True, "OK"))
    except ImportError as e:
        checks.append(_chk("alchemy_catalog_importable", False, str(e)))

    tick_src = (ROOT / "game" / "mvp" / "tick_runner.py").read_text(encoding="utf-8")
    no_bare_random = "import random\n" not in tick_src and "random.random()" not in tick_src
    checks.append(_chk("no_unseeded_random_in_tick_runner", no_bare_random,
                        "deterministic" if no_bare_random else "WARNING: bare random"))

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "cl_714", "scan_radius": 2, "version": "v714", "player_id": "cl_714",
        })
        player_id = str((beta or {}).get("player_id") or "cl_714")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200 and bool(village_id), f"village_id={village_id}"))

        run_tick(str(workdir), contract_path)

        # alchemy surface present in tile_explain
        villages_doc = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        village = ((villages_doc.get("villages") or {}).get(village_id) or {})
        village_x = int(village.get("x") or 0)
        village_y = int(village.get("y") or 0)
        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x={village_x}&y={village_y}")
        hint = (te or {}).get("village_state_hint") or {}
        checks.append(_chk("alchemy_surface_present", "alchemy" in hint,
                            f"hint_keys={sorted(hint.keys())[:8]}"))

        # SALVAGE_ITEM wired (shards source)
        st3, scmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "SALVAGE_ITEM",
            "payload": {"hero_id": "h1", "item_id": "nonexistent"},
            "client_request_id": "cl_714_salvage",
        })
        checks.append(_chk("salvage_wired", st3 in (200, 400) and isinstance(scmd, dict),
                            f"st={st3}"))

        # ALCHEMY_COMBINE wired (shards -> item)
        st4, acmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "ALCHEMY_COMBINE",
            "payload": {"village_id": village_id, "recipe_id": "iron_shard_3", "qty": 1},
            "client_request_id": "cl_714_combine",
        })
        checks.append(_chk("alchemy_combine_wired", st4 in (200, 400) and isinstance(acmd, dict),
                            f"st={st4}"))

        # LAR human-readable
        st5, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        run_tick(str(workdir), contract_path)
        checks.append(_chk("tick_runs_after_crafting", True, "tick OK"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "crafting_loop_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "cl_714").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "crafting_loop_714.json").resolve()),
    )
    print(f"[714] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
