from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _any_equipment_drop(inv_doc: dict) -> list[dict]:
    items = inv_doc.get("items") if isinstance(inv_doc, dict) else None
    assert isinstance(items, list)
    out = []
    for it in items:
        if isinstance(it, dict) and str(it.get("type") or "") == "equipment":
            src = it.get("source") if isinstance(it.get("source"), dict) else {}
            if str(src.get("kind") or "") == "dungeon_clear":
                out.append(it)
    return out


def test_dungeon_reward_mints_hero_gear_with_rarity_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=123, season_length_ticks=100)
    # Enable dungeon raid loop for this test (default is fail-closed OFF).
    (wd / "world_config.json").write_text(
        # squad_cap 100000 = explicit cap opt-out (this pin sends a 2000-unit mass party): this pin predates the P10 cap and
        # its subject is gear minting, not party size.
        json.dumps({"schema": "world_config_v1", "dungeon": {"run_enabled": True, "squad_cap": 100000}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (wd / "contract.json").write_text(json.dumps({"schema": "contract_v0", "world_seed": "123"}, indent=2) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        player_id="player1",
        command_type="REGISTER",
        payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 5, "y": 5},
        client_request_id="reg",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Find player1 village id
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    vid = None
    for k, v in sorted(vmap.items(), key=lambda kv: str(kv[0])):
        if isinstance(v, dict) and str(v.get("owner_id") or "") == "player1":
            vid = str(k)
            break
    assert vid is not None

    # Ensure the village actually owns the troops we want to send (server checks against SSOT).
    v = vmap[vid]
    if not isinstance(v, dict):
        raise AssertionError("VILLAGE_DOC_CORRUPT")
    # Must respect validate_villages troop cap (default 5000 total).
    v["troops"] = {"militia": 2500, "archer": 2500, "scout": 0}
    vmap[vid] = v
    villages["villages"] = vmap
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Find deterministic dungeon POI
    world_seed = "123"
    dx = dy = None
    for x in range(-15, 16):
        for y in range(-15, 16):
            t = get_tile(x, y, world_seed)
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
                dx, dy = x, y
                break
        if dx is not None:
            break
    assert dx is not None and dy is not None

    # Run dungeon raid for up to 10 ticks until we clear the 3-room run.
    # Use oversized troops so the deterministic battle resolves as a win.
    for i in range(1, 11):
        write_command(
            str(wd),
            player_id="player1",
            command_type="DUNGEON_RAID",
            payload={
                "x": int(dx),
                "y": int(dy),
                "troops": {"militia": 1000, "archer": 1000},
                "choice": "hold",
                "from_village_id": vid,
            },
            client_request_id=f"raid_{i}",
        )
        run_tick(str(wd), contract_path=str(wd / "contract.json"))

        # Dungeon raid mutates village troops to reflect battle survivors.
        # For this contract-level test, keep the raid input constant by restoring troop stock.
        villages = _load_json(wd / "villages.json")
        vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
        v = vmap.get(vid)
        if isinstance(v, dict):
            v["troops"] = {"militia": 2500, "archer": 2500, "scout": 0}
            vmap[vid] = v
            villages["villages"] = vmap
            (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        runs_p = wd / "dungeon_runs.json"
        if runs_p.exists():
            runs_doc = _load_json(runs_p)
            runs = runs_doc.get("runs") if isinstance(runs_doc, dict) else None
            if isinstance(runs, dict):
                for _rid, run in sorted(runs.items(), key=lambda kv: str(kv[0])):
                    if not isinstance(run, dict):
                        continue
                    if str(run.get("player_id") or "") != "player1":
                        continue
                    if int(run.get("x") or 0) != int(dx) or int(run.get("y") or 0) != int(dy):
                        continue
                    if str(run.get("status") or "") == "CLEARED":
                        inv = _load_json(wd / "inventory.json")
                        drops = _any_equipment_drop(inv)
                        assert len(drops) >= 1
                        it = drops[0]
                        assert isinstance(it.get("key"), str) and str(it.get("key") or "")
                        assert isinstance(it.get("rarity"), str) and str(it.get("rarity") or "")
                        assert isinstance(it.get("rng_stats"), dict)
                        return

    raise AssertionError("DUNGEON_NOT_CLEARED_IN_TEST_WINDOW")
