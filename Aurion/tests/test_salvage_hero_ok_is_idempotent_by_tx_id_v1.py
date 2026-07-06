from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _append_jsonl(p: Path, obj: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def _setup_workdir(tmp_path: Path) -> str:
    tmp_path.mkdir(parents=True, exist_ok=True)
    wd = tmp_path
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h0")
    run_tick(str(wd), contract_path=str(contract))
    return str(wd)


def test_salvage_hero_ok_is_idempotent_by_tx_id_v1(tmp_path: Path) -> None:
    wd = _setup_workdir(tmp_path)
    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "eq1", "type": "equipment", "key": "helmet_common", "rarity": "common", "qty": 1})
    (Path(wd) / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    wdoc = _load_json(Path(wd) / "world.json")
    cur = int(wdoc.get("tick") or 0)

    cmd1 = {
        "schema": "command_v0",
        "id": "s1",
        "tick": cur,
        "player_id": "tg_1",
        "client_request_id": "tx_salvage_ok",
        "type": "SALVAGE_ITEM",
        "payload": {"hero_id": hero_id, "item_id": "eq1"},
    }
    _append_jsonl(Path(wd) / "commands.jsonl", cmd1)
    run_tick(str(wd), contract_path=str(Path(wd) / "contract.json"))

    rep_path = Path(wd) / "reports" / "salvage_eq1.json"
    assert rep_path.exists()
    rep_bytes_1 = rep_path.read_bytes()

    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("hero_id") == hero_id)
    inv_ids = {it.get("item_id") for it in hero.get("inventory") or [] if isinstance(it, dict)}
    assert "eq1" not in inv_ids
    assert int((hero.get("shards") or {}).get("shard_t1") or 0) == 0
    assert int((hero.get("rarity_shards") or {}).get("uncommon_shard") or 0) == 2

    # Repeat same tx_id in a later tick: must be idempotent and must NOT rewrite the report.
    wdoc = _load_json(Path(wd) / "world.json")
    cur2 = int(wdoc.get("tick") or 0)
    cmd2 = dict(cmd1)
    cmd2["id"] = "s2"
    cmd2["tick"] = cur2
    _append_jsonl(Path(wd) / "commands.jsonl", cmd2)
    run_tick(str(wd), contract_path=str(Path(wd) / "contract.json"))

    rep_bytes_2 = rep_path.read_bytes()
    assert rep_bytes_1 == rep_bytes_2

    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("hero_id") == hero_id)
    inv_ids = {it.get("item_id") for it in hero.get("inventory") or [] if isinstance(it, dict)}
    assert "eq1" not in inv_ids
    assert int((hero.get("shards") or {}).get("shard_t1") or 0) == 0
    assert int((hero.get("rarity_shards") or {}).get("uncommon_shard") or 0) == 2
