"""D2: production HERO_GEAR must not exist canonically in both inventory stores."""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick

REPO = Path(__file__).resolve().parents[1]
CONTRACT = REPO / "game" / "contracts" / "game_contract_v0.json"


def _tick(wd: Path) -> None:
    run_tick(str(wd), contract_path=str(CONTRACT))


def _item(iid: str, owner: str) -> dict:
    return {
        "item_id": iid,
        "type": "equipment",
        "key": "sword_uncommon",
        "slot": "weapon",
        "rarity": "uncommon",
        "affix": "damage_boost",
        "name": "Blade",
        "qty": 1,
        "owner_id": owner,
        "source": {"kind": "dungeon_clear"},
    }


def test_duplicate_item_id_across_surfaces_rejected(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)
    write_command(str(wd), "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0},
                  client_request_id="reg")
    write_command(str(wd), "p1", "HERO_CREATE", {}, client_request_id="hero")
    _tick(wd)

    inv = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    inv["items"] = [_item("dup1", "p1")]
    (wd / "inventory.json").write_text(json.dumps(inv, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    hero = heroes["items"][0]
    hero["inventory"] = [_item("dup1", "p1")]
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "p1", "SALVAGE_ITEM",
                  {"hero_id": hero["hero_id"], "item_id": "dup1"},
                  client_request_id="salv_dup")
    _tick(wd)

    audit = json.loads((wd / "audit.json").read_text(encoding="utf-8"))
    cmds = audit.get("commands_applied") or []
    last = cmds[-1] if cmds else {}
    reason = str((last.get("result") or {}).get("reason") or "")
    assert reason == "item_id_duplicate"

    inv2 = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    assert any(str(i.get("item_id")) == "dup1" for i in inv2.get("items") or []), "item burned on reject"


def test_inventory_json_is_primary_salvage_surface(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)
    write_command(str(wd), "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0},
                  client_request_id="reg")
    write_command(str(wd), "p1", "HERO_CREATE", {}, client_request_id="hero")
    _tick(wd)

    inv = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    inv["items"] = [_item("prod1", "p1")]
    (wd / "inventory.json").write_text(json.dumps(inv, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    hero_id = heroes["items"][0]["hero_id"]

    write_command(str(wd), "p1", "SALVAGE_ITEM",
                  {"hero_id": hero_id, "item_id": "prod1"},
                  client_request_id="salv_prod")
    _tick(wd)

    inv2 = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    assert not any(str(i.get("item_id")) == "prod1" for i in inv2.get("items") or [])
    hero = [h for h in json.loads((wd / "heroes.json").read_text(encoding="utf-8")).get("items") or []
            if h.get("hero_id") == hero_id][0]
    assert int((hero.get("rarity_shards") or {}).get("rare_shard") or 0) == 1
