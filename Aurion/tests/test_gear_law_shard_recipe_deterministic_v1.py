from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _setup_workdir(wd: Path) -> tuple[str, str]:
    wd.mkdir(parents=True, exist_ok=True)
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

    return str(wd), hero_id


def _find_recipe_item(inv_doc: dict) -> dict:
    items = inv_doc.get("items") if isinstance(inv_doc, dict) else None
    assert isinstance(items, list)
    mined = []
    for it in items:
        if not isinstance(it, dict):
            continue
        src = it.get("source") if isinstance(it.get("source"), dict) else {}
        if str(src.get("kind") or "") == "shard_recipe":
            mined.append(it)
    assert len(mined) == 1
    return mined[0]


def test_gear_law_shard_recipe_deterministic_v1(tmp_path: Path) -> None:
    wd1, hero_id1 = _setup_workdir(tmp_path / "w1")
    wd2, hero_id2 = _setup_workdir(tmp_path / "w2")

    for wd, hero_id in ((wd1, hero_id1), (wd2, hero_id2)):
        write_command(
            wd,
            "tg_1",
            "CRAFT_HERO_GEAR_FROM_SHARDS",
            {"hero_id": hero_id, "rarity": "common"},
            client_request_id="tx_recipe",
        )
        run_tick(wd, contract_path=str(Path(wd) / "contract.json"))

    inv1 = _load_json(Path(wd1) / "inventory.json")
    inv2 = _load_json(Path(wd2) / "inventory.json")

    it1 = _find_recipe_item(inv1)
    it2 = _find_recipe_item(inv2)

    # byte-stable representation across workroots
    assert json.dumps(it1, sort_keys=True, ensure_ascii=False) == json.dumps(it2, sort_keys=True, ensure_ascii=False)

    assert it1.get("type") == "equipment"
    assert it1.get("rarity") == "common"
    assert isinstance(it1.get("rng_stats"), dict)
