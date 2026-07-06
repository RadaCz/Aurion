from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_salvage_rejects_locked_item(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "contract.json").write_text("{}", encoding="utf-8")
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="v1")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "eq1", "type": "equipment", "key": "wall_spikes_t1", "qty": 1, "locked": True})
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "tg_1", "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": "eq1"}, client_request_id="s1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    evs = (wd / "events.jsonl").read_text(encoding="utf-8")
    assert "item_locked" in evs
