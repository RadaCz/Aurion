from __future__ import annotations

import json
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from aurion_core.schema_registry import validate_doc
from game.mvp.economy_governor import govern
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.market import create_offer, accept_offer
from game.mvp.ledger import iter_entries


def test_economy_state_schema_valid(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    econ_state = json.loads((wd / "economy_state.json").read_text(encoding="utf-8"))
    econ_metrics = json.loads((wd / "economy_metrics.json").read_text(encoding="utf-8"))
    validate_doc("economy_state.json", econ_state)
    validate_doc("economy_metrics.json", econ_metrics)


def test_governor_pure_function_no_io(tmp_path: Path) -> None:
    before = sorted([p.name for p in tmp_path.iterdir()])
    world = {"params": {"resource_cap": 100}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"wood": 150}, "buildings": {"market": 1}}}}
    market = {"offers": {}}
    ledger = {"heroes": []}
    ruleset = {"economy_state": {"caps": {}}}
    govern(world, villages, market, ledger, tick=1, ruleset=ruleset)
    after = sorted([p.name for p in tmp_path.iterdir()])
    assert before == after


def test_storage_cap_enforced() -> None:
    world = {"params": {"resource_cap": 100}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"wood": 150}, "buildings": {"market": 1}}}}
    market = {"offers": {}}
    ledger = {"heroes": []}
    ruleset = {"economy_state": {}}
    mutations, _ = govern(world, villages, market, ledger, tick=1, ruleset=ruleset)
    muts = [m for m in mutations.get("village_resource_set") if m.get("village_id") == "v1" and m.get("resource") == "wood"]
    assert muts
    assert int(muts[-1].get("value") or 0) == 100


def test_shards_cap_enforced() -> None:
    world = {}
    villages = {"villages": {}}
    market = {"offers": {}}
    ledger = {"heroes": [{"hero_id": "h1", "shards": {"shard_t1": 3000, "shard_t2": 2500}}]}
    ruleset = {"economy_state": {}}
    mutations, _ = govern(world, villages, market, ledger, tick=1, ruleset=ruleset)
    hs = mutations.get("hero_shards_set") or []
    assert hs
    assert hs[0]["hero_id"] == "h1"


def test_market_offer_cap_enforced() -> None:
    world = {}
    villages = {"villages": {}}
    market = {"offers": {"o1": {"creator_id": "p1", "status": "OPEN"}, "o2": {"creator_id": "p1", "status": "OPEN"}}}
    ledger = {"heroes": []}
    ruleset = {"economy_state": {"caps": {"max_offers_per_player": 1}}}
    mutations, _ = govern(world, villages, market, ledger, tick=1, ruleset=ruleset)
    alerts = mutations.get("alerts") or []
    assert any(a.get("type") == "market_offer_cap" for a in alerts)


def test_unit_upkeep_deducts_deterministic() -> None:
    world = {}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"food": 50}, "troops": {"militia": 11}, "buildings": {"market": 1}}}}
    market = {"offers": {}}
    ledger = {"heroes": []}
    ruleset = {"economy_state": {"upkeep_rates": {"food_per_10_troops": 1}}}
    mutations, _ = govern(world, villages, market, ledger, tick=1, ruleset=ruleset)
    deltas = [m for m in mutations.get("village_resource_set") if m.get("resource") == "food" and "delta" in m]
    assert deltas
    assert int(deltas[-1].get("delta") or 0) == -2


def test_market_fees_sink_conservation(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "world_config.json").write_text(json.dumps({"market": {"listing_fee": {"wood": 3}, "accept_fee": {"clay": 2}}}), encoding="utf-8")
    # seed players/villages
    players = {"schema": "players_v0", "schema_version": 1, "players": {"p_seller": {"village_id": "v_s"}, "p_buyer": {"village_id": "v_b"}}}
    villages = {
        "schema": "villages_v0",
        "schema_version": 1,
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 100, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 100, "iron": 0, "food": 0}},
        },
    }
    (wd / "players.json").write_text(json.dumps(players, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    created = create_offer(str(wd), player_id="p_seller", give={"wood": 10}, get={"clay": 5})
    accept_offer(str(wd), player_id="p_buyer", offer_id=created["offer_id"])

    led = list(iter_entries(str(wd)))
    fee_entries = [e for e in led if e.get("category") == "fee"]
    assert fee_entries
    total_fee = 0
    for e in fee_entries:
        amt = e.get("amount") if isinstance(e.get("amount"), dict) else {}
        total_fee += int(amt.get("wood", 0) or 0) + int(amt.get("clay", 0) or 0)
    assert total_fee == 5


def test_dungeon_entry_fee_applies_once(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    # set fee
    Path(wd, "world_config.json").write_text(json.dumps({"dungeon": {"entry_fee": {"food": 2}}}), encoding="utf-8")
    # seed demo and give troops/resources
    from game.mvp.demo_seed import seed_demo
    seed_demo(wd)
    vdoc = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    v = vdoc["villages"]["v_001"]
    v.setdefault("troops", {})["militia"] = 5
    v.setdefault("resources", {})["food"] = 10
    (Path(wd) / "villages.json").write_text(json.dumps(vdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # create hero
    cmds = [
        {"id": "h1", "type": "HERO_CREATE", "player_id": "tg_1", "payload": {"class": "warrior"}},
    ]
    from game.world.map_generator import _poi_at
    # find dungeon
    found = None
    for dx in range(-30, 31):
        for dy in range(-30, 31):
            poi = _poi_at(1, dx, dy)
            if poi and poi.get("type") == "dungeon":
                found = (dx, dy)
                break
        if found:
            break
    assert found is not None
    x, y = found
    # align player physical position with dungeon tile for dungeon enter gate
    pdoc = json.loads((Path(wd) / "players.json").read_text(encoding="utf-8"))
    pdoc.setdefault("players", {})
    ps = pdoc["players"]
    if isinstance(ps, dict) and isinstance(ps.get("tg_1"), dict):
        ps["tg_1"]["x"] = int(x)
        ps["tg_1"]["y"] = int(y)
    (Path(wd) / "players.json").write_text(json.dumps(pdoc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    cmds.append({"id": "d1", "type": "DUNGEON_ENTER", "player_id": "tg_1", "payload": {"hero_id": "hero_tg_1", "x": x, "y": y, "village_id": "v_001", "squad": {"militia": 1, "archer": 0}}})
    for c in cmds:
        world = json.loads((Path(wd) / "world.json").read_text(encoding="utf-8"))
        c["tick"] = int(world.get("tick") or 0)
        with (Path(wd) / "commands.jsonl").open("a", encoding="utf-8") as f:
            f.write(canonical_dumps(c) + "\n")
        run_tick(wd, contract_path="game/CANON_GAME_CORE.md")

    # fee recorded once in ledger
    led = list(iter_entries(wd))
    fees = [e for e in led if e.get("reason") == "dungeon_entry_fee"]
    assert len(fees) == 1


def test_governor_adjusts_rates_when_supply_spikes() -> None:
    world = {"params": {"resource_cap": 10}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"wood": 1000, "clay": 0, "iron": 0, "food": 0}, "buildings": {"market": 1}}}}
    market = {"offers": {}}
    ledger = {"heroes": []}
    ruleset = {"economy_state": {"upkeep_rates": {"food_per_10_troops": 1}}}
    mutations, _ = govern(world, villages, market, ledger, tick=5, ruleset=ruleset)
    st = mutations.get("economy_state")
    assert int((st.get("upkeep_rates") or {}).get("food_per_10_troops") or 0) >= 2


def test_spoilage_applies_after_threshold() -> None:
    world = {"params": {"resource_cap": 100}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"wood": 150}, "buildings": {"market": 1}}}}
    market = {"offers": {}}
    ledger = {"heroes": []}
    ruleset = {"economy_state": {}}
    mutations, _ = govern(world, villages, market, ledger, tick=2, ruleset=ruleset)
    le = mutations.get("ledger_entries") or []
    assert any(e.get("category") == "spoilage" for e in le)


def test_economy_report_written_canonical(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    Path(wd, "world_config.json").write_text(json.dumps({"economy": {"report_every_ticks": 1}}), encoding="utf-8")
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")
    rep = Path(wd) / "reports" / "economy_0.json"
    assert rep.exists()
    obj = json.loads(rep.read_text(encoding="utf-8"))
    assert rep.read_text(encoding="utf-8") == canonical_dumps(obj) + "\n"
