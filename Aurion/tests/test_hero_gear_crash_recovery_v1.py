"""D2: salvage crash recovery converges without duplicate burn/mint."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from game.client_writer import write_command
from game.mvp import tick_runner
from game.mvp.tick_runner import init_workdir, run_tick

REPO = Path(__file__).resolve().parents[1]
CONTRACT = REPO / "game" / "contracts" / "game_contract_v0.json"


def _tick(wd: Path) -> None:
    run_tick(str(wd), contract_path=str(CONTRACT))


def _setup(wd: Path) -> str:
    init_workdir(str(wd), seed=1, season_length_ticks=50)
    write_command(str(wd), "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0},
                  client_request_id="reg")
    write_command(str(wd), "p1", "HERO_CREATE", {}, client_request_id="hero")
    _tick(wd)
    inv = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    inv["items"] = [{
        "item_id": "it1",
        "type": "equipment",
        "key": "sword_uncommon",
        "slot": "weapon",
        "rarity": "uncommon",
        "affix": "damage_boost",
        "name": "Blade",
        "qty": 1,
        "owner_id": "p1",
        "source": {"kind": "dungeon_clear"},
    }]
    (wd / "inventory.json").write_text(json.dumps(inv, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    return str(heroes["items"][0]["hero_id"])


def test_salvage_resume_from_pending_mint_phase(tmp_path: Path) -> None:
    """Item already burned; pending checkpoint must finish shard mint on retry."""
    wd = tmp_path / "w"
    wd.mkdir()
    hero_id = _setup(wd)
    inv = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    inv["items"] = []
    (wd / "inventory.json").write_text(json.dumps(inv, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    hero = heroes["items"][0]
    hero["salvage_pending"] = {
        "tx_resume": {
            "phase": "mint_shards",
            "burned": True,
            "item_id": "it1",
            "item_key": "sword_uncommon",
            "surface": "inventory_json",
            "rarity": "uncommon",
            "token": "rare_shard",
            "yield_amt": 1,
        }
    }
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "p1", "SALVAGE_ITEM",
                  {"hero_id": hero_id, "item_id": "it1"},
                  client_request_id="tx_resume")
    _tick(wd)

    hero2 = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))["items"][0]
    assert int((hero2.get("rarity_shards") or {}).get("rare_shard") or 0) == 1
    assert not (hero2.get("salvage_pending") or {}).get("tx_resume")


def test_salvage_same_tx_id_is_idempotent(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    hero_id = _setup(wd)
    write_command(str(wd), "p1", "SALVAGE_ITEM",
                  {"hero_id": hero_id, "item_id": "it1"},
                  client_request_id="tx_once")
    _tick(wd)
    hero1 = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))["items"][0]
    shards1 = int((hero1.get("rarity_shards") or {}).get("rare_shard") or 0)

    write_command(str(wd), "p1", "SALVAGE_ITEM",
                  {"hero_id": hero_id, "item_id": "it1"},
                  client_request_id="tx_once")
    _tick(wd)
    hero2 = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))["items"][0]
    assert int((hero2.get("rarity_shards") or {}).get("rare_shard") or 0) == shards1 == 1


def test_salvage_fails_mid_mint_then_retries(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    hero_id = _setup(wd)
    fail_once = {"done": False}
    real_write = tick_runner._write_json

    def _fail_final_heroes(path, data):
        p = Path(path)
        if p.name == "heroes.json" and not fail_once["done"]:
            doc = data if isinstance(data, dict) else {}
            hero_items = doc.get("items") or []
            if hero_items and isinstance(hero_items[0], dict):
                rs = hero_items[0].get("rarity_shards") or {}
                if int(rs.get("rare_shard") or 0) >= 1:
                    fail_once["done"] = True
                    raise OSError("injected final heroes persist failure")
        return real_write(path, data)

    with patch.object(tick_runner, "_write_json", _fail_final_heroes):
        write_command(str(wd), "p1", "SALVAGE_ITEM",
                      {"hero_id": hero_id, "item_id": "it1"},
                      client_request_id="tx_fail")
        try:
            _tick(wd)
        except OSError:
            pass

    inv = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    assert not any(str(i.get("item_id")) == "it1" for i in inv.get("items") or [])

    write_command(str(wd), "p1", "SALVAGE_ITEM",
                  {"hero_id": hero_id, "item_id": "it1"},
                  client_request_id="tx_fail")
    _tick(wd)
    hero = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))["items"][0]
    assert int((hero.get("rarity_shards") or {}).get("rare_shard") or 0) == 1


def test_salvage_crash_after_burn_before_checkpoint_recovers(tmp_path: Path) -> None:
    """The item is gone while the durable receipt still says burn_item."""
    wd = tmp_path / "w"
    wd.mkdir()
    hero_id = _setup(wd)
    real_write = tick_runner._write_json
    saw_inventory_burn = {"value": False}

    def _fail_checkpoint_advance(path, data):
        p = Path(path)
        if p.name == "inventory.json":
            items = data.get("items") if isinstance(data, dict) else None
            if isinstance(items, list) and not any(str(i.get("item_id")) == "it1" for i in items):
                saw_inventory_burn["value"] = True
        if p.name == "heroes.json" and saw_inventory_burn["value"]:
            heroes = data.get("items") if isinstance(data, dict) else None
            pending = (heroes[0].get("salvage_pending") or {}).get("tx_gap") if heroes else None
            if isinstance(pending, dict) and pending.get("phase") == "mint_shards":
                raise OSError("injected checkpoint advance failure")
        return real_write(path, data)

    with patch.object(tick_runner, "_write_json", _fail_checkpoint_advance):
        write_command(str(wd), "p1", "SALVAGE_ITEM",
                      {"hero_id": hero_id, "item_id": "it1"},
                      client_request_id="tx_gap")
        try:
            _tick(wd)
        except OSError:
            pass

    inv = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    assert not any(str(i.get("item_id")) == "it1" for i in inv.get("items") or [])
    hero = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))["items"][0]
    assert (hero.get("salvage_pending") or {})["tx_gap"]["phase"] == "burn_item"

    write_command(str(wd), "p1", "SALVAGE_ITEM",
                  {"hero_id": hero_id, "item_id": "it1"},
                  client_request_id="tx_gap")
    _tick(wd)
    hero2 = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))["items"][0]
    assert int((hero2.get("rarity_shards") or {}).get("rare_shard") or 0) == 1
    assert not (hero2.get("salvage_pending") or {}).get("tx_gap")


def _seed_craft_shards(wd: Path, amount: int = 12) -> str:
    hero_id = _setup(wd)
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    heroes["items"][0]["rarity_shards"] = {"rare_shard": amount}
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n",
                                     encoding="utf-8")
    return hero_id


def _retry_craft(wd: Path, hero_id: str, txid: str) -> tuple[dict, dict]:
    write_command(str(wd), "p1", "CRAFT_HERO_GEAR_FROM_SHARDS",
                  {"hero_id": hero_id, "rarity": "uncommon"}, client_request_id=txid)
    _tick(wd)
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    inv = json.loads((wd / "inventory.json").read_text(encoding="utf-8"))
    return heroes["items"][0], inv


def test_craft_crash_after_pending_before_deduction_recovers(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    hero_id = _seed_craft_shards(wd)
    real_write = tick_runner._write_json
    failed = {"value": False}

    def _fail_after_pending(path, data):
        result = real_write(path, data)
        if Path(path).name == "heroes.json" and not failed["value"]:
            hero = (data.get("items") or [{}])[0]
            pending = (hero.get("craft_pending") or {}).get("craft_pending_gap")
            if isinstance(pending, dict) and pending.get("phase") == "deduct_shards":
                failed["value"] = True
                raise OSError("injected after pending")
        return result

    with patch.object(tick_runner, "_write_json", _fail_after_pending):
        write_command(str(wd), "p1", "CRAFT_HERO_GEAR_FROM_SHARDS",
                      {"hero_id": hero_id, "rarity": "uncommon"},
                      client_request_id="craft_pending_gap")
        try:
            _tick(wd)
        except OSError:
            pass

    hero, inv = _retry_craft(wd, hero_id, "craft_pending_gap")
    assert int((hero.get("rarity_shards") or {}).get("rare_shard") or 0) == 0
    crafted = [i for i in inv.get("items") or [] if (i.get("source") or {}).get("kind") == "shard_recipe"]
    assert len(crafted) == 1


def test_craft_crash_after_deduction_before_item_recovers(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    hero_id = _seed_craft_shards(wd)
    real_write = tick_runner._write_json
    failed = {"value": False}

    def _fail_inventory(path, data):
        if Path(path).name == "inventory.json" and not failed["value"]:
            items = data.get("items") if isinstance(data, dict) else None
            if isinstance(items, list) and any((i.get("source") or {}).get("kind") == "shard_recipe" for i in items):
                failed["value"] = True
                raise OSError("injected before crafted item write")
        return real_write(path, data)

    with patch.object(tick_runner, "_write_json", _fail_inventory):
        write_command(str(wd), "p1", "CRAFT_HERO_GEAR_FROM_SHARDS",
                      {"hero_id": hero_id, "rarity": "uncommon"},
                      client_request_id="craft_item_gap")
        try:
            _tick(wd)
        except OSError:
            pass

    hero, inv = _retry_craft(wd, hero_id, "craft_item_gap")
    assert int((hero.get("rarity_shards") or {}).get("rare_shard") or 0) == 0
    crafted = [i for i in inv.get("items") or [] if (i.get("source") or {}).get("kind") == "shard_recipe"]
    assert len(crafted) == 1


def test_craft_crash_after_item_before_receipt_recovers(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    hero_id = _seed_craft_shards(wd)
    real_write = tick_runner._write_json
    item_written = {"value": False}
    failed = {"value": False}

    def _fail_final_receipt(path, data):
        if Path(path).name == "inventory.json":
            result = real_write(path, data)
            item_written["value"] = True
            return result
        if Path(path).name == "heroes.json" and item_written["value"] and not failed["value"]:
            hero = (data.get("items") or [{}])[0]
            if "craft_item_receipt_gap" in (hero.get("shard_recipe_results") or {}):
                failed["value"] = True
                raise OSError("injected before craft receipt")
        return real_write(path, data)

    with patch.object(tick_runner, "_write_json", _fail_final_receipt):
        write_command(str(wd), "p1", "CRAFT_HERO_GEAR_FROM_SHARDS",
                      {"hero_id": hero_id, "rarity": "uncommon"},
                      client_request_id="craft_item_receipt_gap")
        try:
            _tick(wd)
        except OSError:
            pass

    hero, inv = _retry_craft(wd, hero_id, "craft_item_receipt_gap")
    assert int((hero.get("rarity_shards") or {}).get("rare_shard") or 0) == 0
    crafted = [i for i in inv.get("items") or [] if (i.get("source") or {}).get("kind") == "shard_recipe"]
    assert len(crafted) == 1
    assert "craft_item_receipt_gap" in (hero.get("shard_recipe_results") or {})
