from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_hero_market_cannot_list_equipped_item_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    write_command(str(wd), "p_sell", "FOUND_VILLAGE", {}, client_request_id="sv")
    write_command(str(wd), "p_sell", "HERO_CREATE", {"class": "warrior"}, client_request_id="hs")
    run_tick(str(wd), contract_path=str(contract))

    inv_doc = {
        "schema": "inventory_v1",
        "items": [
            {
                "item_id": "eq_hero_1",
                "type": "equipment",
                "key": "helmet_common",
                "slot": "helmet",
                "rarity": "common",
                "owner_id": "p_sell",
                "qty": 1,
            }
        ],
        "equipped": {"helmet": "eq_hero_1"},
    }
    (wd / "inventory.json").write_text(json.dumps(inv_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        "p_sell",
        "HERO_MARKET_LIST",
        {"item_id": "eq_hero_1", "price_gold": 10},
        client_request_id="list1",
    )
    run_tick(str(wd), contract_path=str(contract))

    inv_after = _load_json(wd / "inventory.json")
    assert any((it.get("item_id") == "eq_hero_1") for it in (inv_after.get("items") or []))

    events = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert any('"COMMAND_REJECTED"' in ln and '"hero_market_item_equipped"' in ln for ln in events)
