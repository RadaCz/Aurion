from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_gear_law_shards_required_by_token_v1(tmp_path: Path) -> None:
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

    # rarity="rare" burns token from salvage_yield_map => rare_shard
    hero.setdefault("rarity_shards", {})
    hero["rarity_shards"]["epic_shard"] = 13
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        "tg_1",
        "CRAFT_HERO_GEAR_FROM_SHARDS",
        {"hero_id": hero_id, "rarity": "rare"},
        client_request_id="tx_recipe_fail",
    )
    run_tick(str(wd), contract_path=str(contract))

    # Must reject: need=12, have=11
    audit = _load_json(wd / "audit.json")
    applied = audit.get("commands_applied") or []
    assert isinstance(applied, list) and applied
    last = applied[-1]
    assert isinstance(last, dict)
    res = last.get("result") or {}
    assert bool(res.get("rejected")) is True
    assert str(res.get("reason") or "") == "shard_recipe_missing_shards"
    assert isinstance(res.get("human_hint"), str) and str(res.get("human_hint") or "")

    # Now provide enough shards and succeed.
    heroes2 = _load_json(wd / "heroes.json")
    hero2 = next(x for x in heroes2.get("items") or [] if x.get("hero_id") == hero_id)
    hero2.setdefault("rarity_shards", {})
    hero2["rarity_shards"]["epic_shard"] = 14
    (wd / "heroes.json").write_text(json.dumps(heroes2, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        "tg_1",
        "CRAFT_HERO_GEAR_FROM_SHARDS",
        {"hero_id": hero_id, "rarity": "rare"},
        client_request_id="tx_recipe_ok",
    )
    run_tick(str(wd), contract_path=str(contract))

    heroes_after = _load_json(wd / "heroes.json")
    hero_after = next(x for x in heroes_after.get("items") or [] if x.get("hero_id") == hero_id)
    rarity_shards = hero_after.get("rarity_shards") or {}
    assert int(rarity_shards.get("epic_shard") or 0) == 0

    inv_after = _load_json(wd / "inventory.json")
    inv_items = inv_after.get("items") or []
    assert any(isinstance(it, dict) and str(it.get("type") or "") == "equipment" and str(it.get("rarity") or "") == "rare" for it in inv_items)

    # Report must exist and include a human_hint.
    reports = list((wd / "reports").glob("hero_shard_recipe_*.json"))
    assert len(reports) >= 1
    rep = _load_json(reports[-1])
    assert rep.get("schema") == "hero_shard_recipe_report_v1"
    assert isinstance(rep.get("human_hint"), str) and str(rep.get("human_hint") or "")
