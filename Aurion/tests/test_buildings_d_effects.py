from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.market import create_offer


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def _get_player_village_id(vdoc: dict, pid: str) -> str:
    vmap = vdoc.get("villages") or {}
    for vid, v in vmap.items():
        if isinstance(v, dict) and str(v.get("owner_id") or "") == pid:
            return str(vid)
    raise AssertionError("player village not found")


def test_buildings_d_disabled_no_effect_on_production(tmp_path: Path) -> None:
    """When buildings_d_enabled is False, smelter/tannery must not affect production."""
    wd = tmp_path / "wd_d_disabled"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
        client_request_id="r1",
    )
    run_tick(str(wd), contract_path=str(contract_path))

    vdoc = _read_json(wd / "villages.json")
    vid = _get_player_village_id(vdoc, "p1")

    # Fix tile snapshot so we compare identical base yields.
    v = vdoc["villages"][vid]
    v["tile_resources"] = {"wood": 10, "clay": 10, "iron": 10, "food": 10}
    v["resources"] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}

    # Keep D buildings present but disabled.
    v.setdefault("buildings", {})
    v["buildings"]["smelter"] = 5
    v["buildings"]["tannery"] = 5
    _write_json(wd / "villages.json", vdoc)

    world = _read_json(wd / "world.json")
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["buildings_d_enabled"] = False
    world["params"] = params
    _write_json(wd / "world.json", world)

    before = _read_json(wd / "villages.json")["villages"][vid]["resources"].copy()
    run_tick(str(wd), contract_path=str(contract_path))
    after = _read_json(wd / "villages.json")["villages"][vid]["resources"].copy()

    delta_iron = int(after.get("iron", 0)) - int(before.get("iron", 0))
    delta_food = int(after.get("food", 0)) - int(before.get("food", 0))

    # Compare to the same village with D buildings removed (still disabled).
    vdoc2 = _read_json(wd / "villages.json")
    v2 = vdoc2["villages"][vid]
    v2.setdefault("buildings", {})
    v2["buildings"].pop("smelter", None)
    v2["buildings"].pop("tannery", None)
    v2["resources"] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    _write_json(wd / "villages.json", vdoc2)

    run_tick(str(wd), contract_path=str(contract_path))
    after2 = _read_json(wd / "villages.json")["villages"][vid]["resources"].copy()
    delta_iron2 = int(after2.get("iron", 0))
    delta_food2 = int(after2.get("food", 0))

    assert delta_iron == delta_iron2
    assert delta_food == delta_food2


def test_watchtower_reduces_scout_effect(tmp_path: Path) -> None:
    """Defender watchtower reduces effective scout travel reduction by 1 per level."""
    wd = tmp_path / "wd_watchtower"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    # Register attacker and defender.
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "A", "x": 0, "y": 0}, client_request_id="r1")
    write_command(str(wd), "p2", "REGISTER", {"nickname": "P2", "village_name": "B", "x": 5, "y": 0}, client_request_id="r2")
    run_tick(str(wd), contract_path=str(contract_path))

    vdoc = _read_json(wd / "villages.json")
    v1 = _get_player_village_id(vdoc, "p1")
    v2 = _get_player_village_id(vdoc, "p2")

    # Seed troops.
    vdoc["villages"][v1].setdefault("troops", {})
    vdoc["villages"][v2].setdefault("troops", {})
    vdoc["villages"][v1]["troops"].update({"scout": 5, "militia": 1})
    vdoc["villages"][v2]["troops"].update({"militia": 1})
    _write_json(wd / "villages.json", vdoc)

    world = _read_json(wd / "world.json")
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["buildings_d_enabled"] = True
    world["params"] = params
    _write_json(wd / "world.json", world)

    def _attack_and_get_payload() -> dict:
        run_tick(str(wd), contract_path=str(contract_path))  # advance tick so command tick is fresh
        tick_now = int(_read_json(wd / "world.json").get("tick", 0) or 0)
        write_command(
            str(wd),
            "p1",
            "ATTACK",
            {"from_village_id": v1, "to_village_id": v2, "troops": {"scout": 5, "militia": 1}},
            client_request_id=f"atk_{tick_now}",
            tick=tick_now,
        )
        run_tick(str(wd), contract_path=str(contract_path))
        events = [json.loads(x) for x in (wd / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        ev = next(e for e in reversed(events) if e.get("type") == "BATTLE_RESOLVE")
        return ev.get("payload") or {}
    # no watchtower
    payload1 = _attack_and_get_payload()

    # reset troops + set watchtower
    vdoc = _read_json(wd / "villages.json")
    vdoc["villages"][v1]["troops"].update({"scout": 5, "militia": 1})
    vdoc["villages"][v2]["troops"].update({"militia": 1})
    vdoc["villages"][v2].setdefault("buildings", {})
    vdoc["villages"][v2]["buildings"]["watchtower"] = 1
    _write_json(wd / "villages.json", vdoc)

    payload2 = _attack_and_get_payload()

    # Expected base travel from actual coords + params
    world = _read_json(wd / "world.json")
    per_tile = int(((world.get("params") or {}) if isinstance(world.get("params"), dict) else {}).get("travel_time_ticks", 1) or 0)
    vdoc = _read_json(wd / "villages.json")
    sx, sy = int(vdoc["villages"][v1].get("x", 0) or 0), int(vdoc["villages"][v1].get("y", 0) or 0)
    tx, ty = int(vdoc["villages"][v2].get("x", 0) or 0), int(vdoc["villages"][v2].get("y", 0) or 0)
    dist = abs(sx - tx) + abs(sy - ty)
    expected_base = int(per_tile) * int(dist)

    assert int(payload1.get("travel_ticks_base") or 0) == expected_base
    assert int(payload2.get("travel_ticks_base") or 0) == expected_base

    # Watchtower reduces effective reduction => travel_after_scout must be >= without tower
    after1 = int(payload1.get("travel_ticks_after_scout") or 0)
    after2 = int(payload2.get("travel_ticks_after_scout") or 0)
    assert after2 >= after1

    # And effective_scout_reduction should be lower by exactly 1 when watchtower=1 (unless already 0)
    eff1 = int(payload1.get("effective_scout_reduction") or 0)
    eff2 = int(payload2.get("effective_scout_reduction") or 0)
    assert eff2 == max(0, eff1 - 1)


def test_market_hall_reduces_listing_fee(tmp_path: Path) -> None:
    """market_hall reduces listing fee by 10% per level (cap 50%), gated by buildings_d_enabled."""
    wd = tmp_path / "wd_market_hall"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    # world_config: listing fee is 100 food
    cfg = {
        "market": {
            "listing_fee": {"food": 100},
            "accept_fee": {},
        }
    }
    (wd / "world_config.json").write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="r1")
    run_tick(str(wd), contract_path=str(contract_path))

    # enable D
    world = _read_json(wd / "world.json")
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["buildings_d_enabled"] = True
    world["params"] = params
    _write_json(wd / "world.json", world)

    vdoc = _read_json(wd / "villages.json")
    vid = _get_player_village_id(vdoc, "p1")
    vdoc["villages"][vid].setdefault("resources", {})
    vdoc["villages"][vid]["resources"].update({"food": 1000, "wood": 0, "clay": 0, "iron": 0})
    vdoc["villages"][vid].setdefault("buildings", {})
    vdoc["villages"][vid]["buildings"]["market"] = 1
    _write_json(wd / "villages.json", vdoc)

    # no market_hall => fee=100
    create_offer(str(wd), player_id="p1", give={"wood": 1}, get={"clay": 1}, client_tx_id="t1")
    ledger_lines = (wd / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
    fee_entries = [json.loads(x) for x in ledger_lines if x.strip()]
    fee_entries = [e for e in fee_entries if isinstance(e, dict) and e.get("reason") == "market_listing_fee"]
    assert fee_entries
    fee1 = fee_entries[-1]["amount"].get("food")
    assert int(fee1 or 0) == 100

    # add market_hall lvl1 => fee=90
    vdoc = _read_json(wd / "villages.json")
    vdoc["villages"][vid].setdefault("buildings", {})
    vdoc["villages"][vid]["buildings"]["market_hall"] = 1
    _write_json(wd / "villages.json", vdoc)

    create_offer(str(wd), player_id="p1", give={"wood": 1}, get={"clay": 1}, client_tx_id="t2")
    ledger_lines2 = (wd / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
    fee_entries2 = [json.loads(x) for x in ledger_lines2 if x.strip()]
    fee2 = fee_entries2[-1]["amount"].get("food")
    assert int(fee2 or 0) == 90
