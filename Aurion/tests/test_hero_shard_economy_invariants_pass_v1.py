from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tools.game_hero_shard_economy_invariants import export_game_hero_shard_economy_invariants


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_hero_shard_economy_invariants_pass_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h0")
    run_tick(str(wd), contract_path=str(contract))

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in (heroes.get("items") or []) if x.get("owner_id") == "tg_1")
    hero_id = str(hero.get("hero_id") or "")
    assert hero_id

    # Add 5 common items and salvage them => 5 * 2 = 10 uncommon_shard
    hero.setdefault("inventory", [])
    for i in range(5):
        hero["inventory"].append(
            {"item_id": f"eq{i}", "type": "equipment", "key": "helmet_common", "rarity": "common", "qty": 1}
        )
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    for i in range(5):
        write_command(
            str(wd),
            "tg_1",
            "SALVAGE_ITEM",
            {"hero_id": hero_id, "item_id": f"eq{i}"},
            client_request_id=f"s{i}",
        )
    run_tick(str(wd), contract_path=str(contract))

    heroes_after_salvage = _load_json(wd / "heroes.json")
    hero_after_salvage = next(x for x in (heroes_after_salvage.get("items") or []) if x.get("hero_id") == hero_id)
    assert int((hero_after_salvage.get("rarity_shards") or {}).get("uncommon_shard") or 0) == 10

    # Burn 10 uncommon_shard and mint 1 item.
    write_command(
        str(wd),
        "tg_1",
        "CRAFT_HERO_GEAR_FROM_SHARDS",
        {"hero_id": hero_id, "rarity": "common"},
        client_request_id="tx_recipe",
    )
    run_tick(str(wd), contract_path=str(contract))

    report_path = export_game_hero_shard_economy_invariants(repo_root=Path(__file__).resolve().parents[1], work_root=wd)
    rep = _load_json(report_path)
    assert rep.get("schema") == "game_hero_shard_economy_invariants_v1"
    assert rep.get("ok") is True

    totals = rep.get("computed_totals") or {}
    minted = totals.get("minted_shards_by_token") or {}
    burned = totals.get("burned_shards_by_token") or {}
    in_heroes = totals.get("in_heroes_by_token") or {}
    assert int(minted.get("uncommon_shard") or 0) == 10
    assert int(burned.get("uncommon_shard") or 0) == 10
    assert int(in_heroes.get("uncommon_shard") or 0) == 0
