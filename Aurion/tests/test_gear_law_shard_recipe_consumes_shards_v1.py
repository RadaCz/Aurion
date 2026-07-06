from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_gear_law_shard_recipe_consumes_shards_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h0")
    run_tick(str(wd), contract_path=str(contract))

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = str(hero.get("hero_id") or "")
    assert hero_id

    # rarity="common" burns token from salvage_yield_map => uncommon_shard
    hero.setdefault("rarity_shards", {})
    hero["rarity_shards"]["uncommon_shard"] = 10
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        "tg_1",
        "CRAFT_HERO_GEAR_FROM_SHARDS",
        {"hero_id": hero_id, "rarity": "common"},
        client_request_id="tx_recipe",
    )
    run_tick(str(wd), contract_path=str(contract))

    heroes_after = _load_json(wd / "heroes.json")
    hero_after = next(x for x in heroes_after.get("items") or [] if x.get("hero_id") == hero_id)
    rarity_shards = hero_after.get("rarity_shards") or {}
    assert int(rarity_shards.get("uncommon_shard") or 0) == 0
