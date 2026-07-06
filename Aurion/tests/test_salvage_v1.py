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


def test_salvage_item_mints_shards_and_burns_item(tmp_path: Path) -> None:
    wd = _setup_workdir(tmp_path)
    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "eq1", "type": "equipment", "key": "helmet_common", "rarity": "common", "qty": 1})
    (Path(wd) / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "tg_1", "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": "eq1"}, client_request_id="s0")
    run_tick(str(wd), contract_path=str(Path(wd) / "contract.json"))

    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("hero_id") == hero_id)
    inv_ids = {it.get("item_id") for it in hero.get("inventory") or [] if isinstance(it, dict)}
    shards = hero.get("shards") or {}
    rarity_shards = hero.get("rarity_shards") or {}
    assert "eq1" not in inv_ids
    assert int(shards.get("shard_t1") or 0) == 0
    assert int(rarity_shards.get("uncommon_shard") or 0) == 2


def test_shards_cannot_go_negative(tmp_path: Path) -> None:
    wd = _setup_workdir(tmp_path)
    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "bp1", "type": "blueprint", "key": "bp_scout_lens", "qty": 1})
    hero["inventory"].append({"item_id": "m1", "type": "salvage", "key": "iron_scrap", "qty": 2})
    hero["inventory"].append({"item_id": "m2", "type": "salvage", "key": "leather_strip", "qty": 1})
    hero["shards"] = {"shard_t1": 1}
    (Path(wd) / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    villages = _load_json(Path(wd) / "villages.json")
    vid = next(k for k, v in (villages.get("villages") or {}).items() if v.get("owner_id") == "tg_1")
    v = villages["villages"][vid]
    v.setdefault("buildings", {})
    v["buildings"]["workshop"] = 1
    (Path(wd) / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        "tg_1",
        "CRAFT_ITEM",
        {"hero_id": hero_id, "village_id": vid, "blueprint_key": "bp_scout_lens", "materials": {"iron_scrap": 2, "leather_strip": 1}},
        client_request_id="c0",
    )
    run_tick(str(wd), contract_path=str(Path(wd) / "contract.json"))
    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("hero_id") == hero_id)
    assert int(hero.get("shards", {}).get("shard_t1") or 0) >= 0


def test_crafting_consumes_shards_deterministic(tmp_path: Path) -> None:
    wd1 = _setup_workdir(tmp_path / "w1")
    wd2 = _setup_workdir(tmp_path / "w2")
    for wd in (wd1, wd2):
        heroes = _load_json(Path(wd) / "heroes.json")
        hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
        hero_id = hero["hero_id"]
        hero.setdefault("inventory", [])
        hero["inventory"].append({"item_id": "bp1", "type": "blueprint", "key": "bp_scout_lens", "qty": 1})
        hero["inventory"].append({"item_id": "m1", "type": "salvage", "key": "iron_scrap", "qty": 2})
        hero["inventory"].append({"item_id": "m2", "type": "salvage", "key": "leather_strip", "qty": 1})
        hero["shards"] = {"shard_t1": 1}
        (Path(wd) / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        villages = _load_json(Path(wd) / "villages.json")
        vid = next(k for k, v in (villages.get("villages") or {}).items() if v.get("owner_id") == "tg_1")
        v = villages["villages"][vid]
        v.setdefault("buildings", {})
        v["buildings"]["workshop"] = 1
        (Path(wd) / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        write_command(
            str(wd),
            "tg_1",
            "CRAFT_ITEM",
            {"hero_id": hero_id, "village_id": vid, "blueprint_key": "bp_scout_lens", "materials": {"iron_scrap": 2, "leather_strip": 1}},
            client_request_id="c0",
        )
        run_tick(str(wd), contract_path=str(Path(wd) / "contract.json"))

    r1 = _load_json(Path(wd1) / "heroes.json")
    r2 = _load_json(Path(wd2) / "heroes.json")
    h1 = next(x for x in r1.get("items") or [] if x.get("owner_id") == "tg_1")
    h2 = next(x for x in r2.get("items") or [] if x.get("owner_id") == "tg_1")
    shards1 = int(h1.get("shards", {}).get("shard_t1") or 0)
    shards2 = int(h2.get("shards", {}).get("shard_t1") or 0)
    assert shards1 == shards2 == 0


def test_salvage_idempotent_by_tx_id(tmp_path: Path) -> None:
    wd = _setup_workdir(tmp_path)
    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "eq1", "type": "equipment", "key": "helmet_common", "rarity": "common", "qty": 1})
    (Path(wd) / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    wdoc = _load_json(Path(wd) / "world.json")
    cur = int(wdoc.get("tick") or 0)
    cmd1 = {"schema": "command_v0", "id": "s1", "tick": cur, "player_id": "tg_1", "client_request_id": "tx_salvage", "type": "SALVAGE_ITEM", "payload": {"hero_id": hero_id, "item_id": "eq1"}}
    cmd2 = {"schema": "command_v0", "id": "s2", "tick": cur, "player_id": "tg_1", "client_request_id": "tx_salvage", "type": "SALVAGE_ITEM", "payload": {"hero_id": hero_id, "item_id": "eq1"}}
    _append_jsonl(Path(wd) / "commands.jsonl", cmd1)
    _append_jsonl(Path(wd) / "commands.jsonl", cmd2)
    run_tick(str(wd), contract_path=str(Path(wd) / "contract.json"))

    heroes = _load_json(Path(wd) / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("hero_id") == hero_id)
    shards = hero.get("shards") or {}
    rarity_shards = hero.get("rarity_shards") or {}
    assert int(shards.get("shard_t1") or 0) == 0
    assert int(rarity_shards.get("uncommon_shard") or 0) == 2
    inv_ids = {it.get("item_id") for it in hero.get("inventory") or [] if isinstance(it, dict)}
    assert "eq1" not in inv_ids


def test_salvage_rejects_squad_gear_by_law_v1(tmp_path: Path) -> None:
    wd = _setup_workdir(tmp_path)
    wd_p = Path(wd)

    heroes = _load_json(wd_p / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "eq1", "type": "equipment", "key": "wall_spikes_t1", "qty": 1})
    (wd_p / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    lines_before = (wd_p / "events.jsonl").read_text(encoding="utf-8").splitlines()
    write_command(str(wd), "tg_1", "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": "eq1"}, client_request_id="tx_rej")
    run_tick(str(wd), contract_path=str(wd_p / "contract.json"))

    # Verify a salvage-specific reject event was appended in this tick.
    lines_after = (wd_p / "events.jsonl").read_text(encoding="utf-8").splitlines()
    new_lines = lines_after[len(lines_before):]
    new_events = []
    for ln in new_lines:
        try:
            new_events.append(json.loads(ln))
        except (json.JSONDecodeError, TypeError, ValueError):
            continue

    def _etype(e):
        if isinstance(e, dict):
            return str(e.get("type") or e.get("event_type") or "")
        return ""

    def _blob(e):
        try:
            return json.dumps(e, sort_keys=True)
        except (TypeError, ValueError):
            return ""

    assert any(_etype(e) == "ITEM_SALVAGE_REJECTED" for e in new_events)
    assert any("gear_law_squad_salvage_forbidden" in _blob(e) for e in new_events)

    # Item must remain and no shards must be minted.
    heroes2 = _load_json(wd_p / "heroes.json")
    hero2 = next(x for x in heroes2.get("items") or [] if x.get("hero_id") == hero_id)
    inv_ids = {it.get("item_id") for it in hero2.get("inventory") or [] if isinstance(it, dict)}
    assert "eq1" in inv_ids
    shards = hero2.get("shards") or {}
    rarity_shards = hero2.get("rarity_shards") or {}
    assert int(shards.get("shard_t1") or 0) == 0
    assert int(rarity_shards.get("uncommon_shard") or 0) == 0


