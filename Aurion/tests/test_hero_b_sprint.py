from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _save(p: Path, obj):
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def test_b_sprint_perk_modifiers_flag_affects_production(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    (wd / "contract.json").write_text("{}", encoding="utf-8")

    # Register player + create hero
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="r1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    write_command(str(wd), player_id="p1", command_type="HERO_CREATE", payload={"class": "warrior"}, client_request_id="h1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Force hero to level 2
    heroes = _load(wd / "heroes.json")
    hero = next(it for it in heroes.get("items", []) if it.get("owner_id") == "p1")
    hero["xp"] = 100
    _save(wd / "heroes.json", heroes)
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Buy perk (food production +50 milli)
    write_command(str(wd), player_id="p1", command_type="HERO_BUY_PERK", payload={"perk_key": "PERK_LOGISTICS_I"}, client_request_id="perk1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Enable hero modifiers
    world = _load(wd / "world.json")
    world.setdefault("params", {})
    world["params"]["heroes_modifiers_enabled"] = True
    _save(wd / "world.json", world)

    villages = _load(wd / "villages.json")
    v1 = next(vid for vid, v in villages.get("villages", {}).items() if isinstance(v, dict) and v.get("owner_id") == "p1")

    before = int(villages["villages"][v1]["resources"].get("food", 0) or 0)
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    after = int(_load(wd / "villages.json")["villages"][v1]["resources"].get("food", 0) or 0)
    assert after > before


def test_b_sprint_cast_spell_sets_cooldown_and_consumes_scroll(tmp_path: Path) -> None:
    wd = tmp_path / "wd2"
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    (wd / "contract.json").write_text("{}", encoding="utf-8")

    (wd / "contract.json").write_text("{}", encoding="utf-8")

    # Register 2 players
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="r1")
    write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "P2", "village_name": "V2", "x": 1, "y": 0}, client_request_id="r2")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Create hero and inject spellbook + scroll
    write_command(str(wd), player_id="p1", command_type="HERO_CREATE", payload={"class": "mage"}, client_request_id="h1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    heroes = _load(wd / "heroes.json")
    hero = next(it for it in heroes.get("items", []) if it.get("owner_id") == "p1")
    hero["spellbook"] = ["siphon_food"]
    hero["spell_loadout"] = ["siphon_food"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "sc1", "type": "scroll", "key": "scroll_siphon", "qty": 2})
    _save(wd / "heroes.json", heroes)

    villages = _load(wd / "villages.json")
    v2 = next(vid for vid, v in villages.get("villages", {}).items() if isinstance(v, dict) and v.get("owner_id") == "p2")
    villages["villages"][v2].setdefault("resources", {})
    villages["villages"][v2]["resources"]["food"] = 10
    _save(wd / "villages.json", villages)

    # Cast spell once
    write_command(str(wd), player_id="p1", command_type="HERO_CAST_SPELL", payload={"hero_id": "hero_p1", "spell_key": "siphon_food", "target_village_id": v2}, client_request_id="c1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Verify scroll consumed and cooldown set
    heroes2 = _load(wd / "heroes.json")
    h2 = next(it for it in heroes2.get("items", []) if it.get("owner_id") == "p1")
    qty = next(it["qty"] for it in h2.get("inventory", []) if it.get("item_id") == "sc1")
    assert int(qty) == 1
    assert int((h2.get("spell_cooldowns") or {}).get("siphon_food", 0) or 0) > int(_load(wd / "world.json").get("tick", 0) or 0)

    # Second cast in cooldown window should be rejected
    write_command(str(wd), player_id="p1", command_type="HERO_CAST_SPELL", payload={"hero_id": "hero_p1", "spell_key": "siphon_food", "target_village_id": v2}, client_request_id="c2")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    # engine writes a COMMAND_REJECTED event
    ev_lines = [json.loads(x) for x in (wd / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    rejected = [e for e in ev_lines if isinstance(e, dict) and e.get("type") == "COMMAND_REJECTED" and (e.get("payload") or {}).get("command_type") == "HERO_CAST_SPELL"]
    assert rejected


def test_b_sprint_equip_item_affects_modifiers(tmp_path: Path) -> None:
    wd = tmp_path / "wd3"
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    (wd / "contract.json").write_text("{}", encoding="utf-8")

    (wd / "contract.json").write_text("{}", encoding="utf-8")

    (wd / "contract.json").write_text("{}", encoding="utf-8")

    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="r1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    write_command(str(wd), player_id="p1", command_type="HERO_CREATE", payload={"class": "warrior"}, client_request_id="h1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    heroes = _load(wd / "heroes.json")
    hero = next(it for it in heroes.get("items", []) if it.get("owner_id") == "p1")
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "eq1", "type": "equipment", "key": "gear_token_t1", "qty": 1})
    _save(wd / "heroes.json", heroes)

    write_command(str(wd), player_id="p1", command_type="HERO_EQUIP_ITEM", payload={"hero_id": "hero_p1", "item_id": "eq1", "slot": "trinket"}, client_request_id="e1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    heroes2 = _load(wd / "heroes.json")
    h2 = next(it for it in heroes2.get("items", []) if it.get("owner_id") == "p1")
    mods = h2.get("modifiers_milli")
    assert isinstance(mods, dict)
    assert int(mods.get("production_food_milli", 0) or 0) >= 50
