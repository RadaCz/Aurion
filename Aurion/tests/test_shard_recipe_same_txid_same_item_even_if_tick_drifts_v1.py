from __future__ import annotations

import json
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir, run_tick
# run_tick imported above
from game.client_writer import write_command


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _setup_workdir(wd: Path) -> str:
    wd.mkdir(parents=True, exist_ok=True)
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

    # Give exactly enough shards for a common craft (10 uncommon_shard).
    hero["rarity_shards"] = {"uncommon_shard": 10}
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return hero_id


def _find_crafted_item(inv_doc: dict, txid: str) -> dict:
    for it in inv_doc.get("items") or []:
        if not isinstance(it, dict):
            continue
        src = it.get("source") or {}
        if isinstance(src, dict) and str(src.get("kind") or "") == "shard_recipe" and str(src.get("txid") or "") == txid:
            return it
    raise AssertionError("crafted item not found")


def test_shard_recipe_same_txid_same_item_even_if_tick_drifts_v1(tmp_path: Path) -> None:
    wd_a = tmp_path / "a"
    wd_b = tmp_path / "b"

    hero_a = _setup_workdir(wd_a)
    hero_b = _setup_workdir(wd_b)
    assert hero_a == hero_b

    contract_a = wd_a / "contract.json"
    contract_b = wd_b / "contract.json"

    # Drift tick in B by running an extra tick with no commands.
    run_tick(str(wd_b), contract_path=str(contract_b))

    txid = "r0"
    write_command(
        str(wd_a),
        "tg_1",
        "CRAFT_HERO_GEAR_FROM_SHARDS",
        {"hero_id": hero_a, "rarity": "common"},
        client_request_id=txid,
    )
    write_command(
        str(wd_b),
        "tg_1",
        "CRAFT_HERO_GEAR_FROM_SHARDS",
        {"hero_id": hero_b, "rarity": "common"},
        client_request_id=txid,
    )

    run_tick(str(wd_a), contract_path=str(contract_a))
    run_tick(str(wd_b), contract_path=str(contract_b))

    inv_a = _load_json(wd_a / "inventory.json")
    inv_b = _load_json(wd_b / "inventory.json")

    item_a = _find_crafted_item(inv_a, txid)
    item_b = _find_crafted_item(inv_b, txid)

    # Byte-identical canonical payload.
    assert canonical_dumps(item_a) == canonical_dumps(item_b)
