from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_salvage_inventory_json_squad_reject_v1(tmp_path: Path):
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
                "key": "wall_spikes_t1",
                "slot": "head",
                "qty": 1,
                "owner_id": "tg_1",
            }
        ],
        "equipped": {},
    }
    (wd / "inventory.json").write_text(json.dumps(inv_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "tg_1", "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": "inv_eq1"}, client_request_id="s0")
    run_tick(str(wd), contract_path=str(contract))

    inv_after = _load_json(wd / "inventory.json")
    assert any(str(it.get("item_id") or "") == "inv_eq1" for it in (inv_after.get("items") or []))

    rep = wd / "reports" / "gear_law_reject_inv_eq1.json"
    assert rep.exists()
    rep_obj = _load_json(rep)
    assert rep_obj.get("schema") == "gear_law_reject_v1"
    assert rep_obj.get("ok") is False
    assert rep_obj.get("reason") == "gear_law_squad_salvage_forbidden"
