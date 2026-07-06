from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_salvage_idempotent_prevents_double_burn_v1(tmp_path: Path) -> None:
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

    inv_doc = {
        "schema": "inventory_v1",
        "items": [
            {
                "item_id": "inv_eq1",
                "type": "equipment",
                "key": "helmet_common",
                "slot": "head",
                "rarity": "common",
                "affix": "",
                "qty": 1,
                "owner_id": "tg_1",
            }
        ],
        "equipped": {},
    }
    (wd / "inventory.json").write_text(json.dumps(inv_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # First salvage burns the item + mints shards.
    write_command(str(wd), "tg_1", "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": "inv_eq1"}, client_request_id="s0")
    run_tick(str(wd), contract_path=str(contract))

    heroes_after = _load_json(wd / "heroes.json")
    hero_after = next(x for x in (heroes_after.get("items") or []) if x.get("hero_id") == hero_id)
    shards_1 = int((hero_after.get("rarity_shards") or {}).get("uncommon_shard") or 0)
    assert shards_1 > 0

    inv_after = _load_json(wd / "inventory.json")
    assert all(str(it.get("item_id") or "") != "inv_eq1" for it in (inv_after.get("items") or []))

    # Second salvage with a different txid must NOT mint again.
    write_command(str(wd), "tg_1", "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": "inv_eq1"}, client_request_id="s1")
    run_tick(str(wd), contract_path=str(contract))

    heroes_after2 = _load_json(wd / "heroes.json")
    hero_after2 = next(x for x in (heroes_after2.get("items") or []) if x.get("hero_id") == hero_id)
    shards_2 = int((hero_after2.get("rarity_shards") or {}).get("uncommon_shard") or 0)
    assert shards_2 == shards_1

    events = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert any('"COMMAND_REJECTED"' in ln and '"item_not_found"' in ln for ln in events)
