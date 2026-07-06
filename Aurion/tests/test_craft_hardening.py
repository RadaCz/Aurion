from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_recipe_schema_strict(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "contract.json").write_text("{}", encoding="utf-8")
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="v1")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    villages = _load_json(wd / "villages.json")
    vid = next(k for k, v in (villages.get("villages") or {}).items() if v.get("owner_id") == "tg_1")
    v = villages["villages"][vid]
    v.setdefault("buildings", {})
    v["buildings"]["workshop"] = 1
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "bp1", "type": "blueprint", "key": "bp_scout_lens", "qty": 1})
    hero["inventory"].append({"item_id": "m1", "type": "salvage", "key": "iron_scrap", "qty": 2})
    hero["inventory"].append({"item_id": "m2", "type": "salvage", "key": "leather_strip", "qty": 1})
    hero["shards"] = {"shard_t1": 1}
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # mismatch materials
    write_command(str(wd), "tg_1", "CRAFT_ITEM", {"hero_id": hero_id, "village_id": vid, "blueprint_key": "bp_scout_lens", "materials": {"iron_scrap": 1, "leather_strip": 1}}, client_request_id="c1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    evs = (wd / "events.jsonl").read_text(encoding="utf-8")
    assert "craft_mats_mismatch" in evs


def test_craft_report_written(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "contract.json").write_text("{}", encoding="utf-8")
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="v1")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    villages = _load_json(wd / "villages.json")
    vid = next(k for k, v in (villages.get("villages") or {}).items() if v.get("owner_id") == "tg_1")
    v = villages["villages"][vid]
    v.setdefault("buildings", {})
    v["buildings"]["workshop"] = 1
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "bp1", "type": "blueprint", "key": "bp_scout_lens", "qty": 1})
    hero["inventory"].append({"item_id": "m1", "type": "salvage", "key": "iron_scrap", "qty": 2})
    hero["inventory"].append({"item_id": "m2", "type": "salvage", "key": "leather_strip", "qty": 1})
    hero["shards"] = {"shard_t1": 1}
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "tg_1", "CRAFT_ITEM", {"hero_id": hero_id, "village_id": vid, "blueprint_key": "bp_scout_lens", "materials": {"iron_scrap": 2, "leather_strip": 1}}, client_request_id="c1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    reports = list((wd / "reports").glob("craft_*.json"))
    assert reports
