from __future__ import annotations

import builtins
import json
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from aurion_core.schema_registry import validate_doc
from game.mvp.economy_governor import govern as economy_govern
from game.mvp.tick_runner import init_workdir, run_tick


def _apply_village_mutations(villages: dict, muts: dict) -> None:
    for m in muts.get("village_resource_set") or []:
        if not isinstance(m, dict):
            continue
        vid = str(m.get("village_id") or "")
        v = (villages.get("villages") or {}).get(vid)
        if not isinstance(v, dict):
            continue
        v.setdefault("resources", {})
        res = v.get("resources")
        if not isinstance(res, dict):
            res = {}
            v["resources"] = res
        rk = str(m.get("resource") or "")
        if "value" in m:
            res[rk] = int(m.get("value") or 0)
        if "delta" in m:
            res[rk] = int(res.get(rk, 0) or 0) + int(m.get("delta") or 0)
            if res[rk] < 0:
                res[rk] = 0


# NOTE: schema validity is covered by tests/test_economy_governor_v1.py


def test_governor_pure_function_no_io() -> None:
    world = {"params": {"resource_cap": 10}}
    villages = {"villages": {}}
    market = {"offers": {}}
    ledger = {"wallet_supply": 0, "shards_supply": 0, "heroes": []}
    ruleset = {"params": {}}

    old_open = builtins.open
    def _blocked(*args, **kwargs):
        raise AssertionError("IO not allowed")
    builtins.open = _blocked
    try:
        economy_govern(world, villages, market, ledger, 0, ruleset)
    finally:
        builtins.open = old_open


def test_storage_cap_enforced() -> None:
    world = {"params": {"resource_cap": 10}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"wood": 50}}}}
    market = {"offers": {}}
    ledger = {"wallet_supply": 0, "shards_supply": 0, "heroes": []}
    ruleset = {"params": {}}
    muts, _ = economy_govern(world, villages, market, ledger, 1, ruleset)
    _apply_village_mutations(villages, muts)
    assert int(villages["villages"]["v1"]["resources"]["wood"]) <= 10


def test_shards_cap_enforced() -> None:
    world = {"params": {"resource_cap": 10}}
    villages = {"villages": {}}
    market = {"offers": {}}
    ledger = {"wallet_supply": 0, "shards_supply": 0, "heroes": [{"hero_id": "h1", "shards": {"shard_t1": 9999}}]}
    ruleset = {"params": {}}
    muts, _ = economy_govern(world, villages, market, ledger, 1, ruleset)
    hs = muts.get("hero_shards_set") or []
    assert hs and int(hs[0]["shards"]["shard_t1"]) <= 2000


def test_market_offer_cap_enforced() -> None:
    world = {"params": {"resource_cap": 10}}
    villages = {"villages": {}}
    market = {"offers": {"o1": {"creator_id": "p1", "status": "OPEN"}, "o2": {"creator_id": "p1", "status": "OPEN"}, "o3": {"creator_id": "p1", "status": "OPEN"}}}
    ledger = {"wallet_supply": 0, "shards_supply": 0, "heroes": []}
    ruleset = {"economy_state": {"caps": {"max_offers_per_player": 1}}, "params": {}}
    muts, _ = economy_govern(world, villages, market, ledger, 1, ruleset)
    alerts = muts.get("alerts") or []
    assert any(a.get("type") == "market_offer_cap" for a in alerts)


def test_unit_upkeep_deducts_deterministic() -> None:
    world = {"params": {"resource_cap": 100}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"food": 10}, "troops": {"militia": 10}}}}
    market = {"offers": {}}
    ledger = {"wallet_supply": 0, "shards_supply": 0, "heroes": []}
    ruleset = {"economy_state": {"upkeep_rates": {"food_per_10_troops": 1}}, "params": {}}
    muts, _ = economy_govern(world, villages, market, ledger, 5, ruleset)
    _apply_village_mutations(villages, muts)
    assert int(villages["villages"]["v1"]["resources"]["food"]) == 9


def test_governor_adjusts_rates_when_supply_spikes() -> None:
    world = {"params": {"resource_cap": 10}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"wood": 1000}}}}
    market = {"offers": {}}
    ledger = {"wallet_supply": 0, "shards_supply": 0, "heroes": []}
    ruleset = {"params": {}}
    muts, _ = economy_govern(world, villages, market, ledger, 10, ruleset)
    state = muts.get("economy_state") or {}
    assert int((state.get("upkeep_rates") or {}).get("food_per_10_troops") or 0) >= 2


def test_spoilage_applies_after_threshold() -> None:
    world = {"params": {"resource_cap": 10}}
    villages = {"villages": {"v1": {"owner_id": "p1", "resources": {"wood": 20}}}}
    market = {"offers": {}}
    ledger = {"wallet_supply": 0, "shards_supply": 0, "heroes": []}
    ruleset = {"params": {}}
    muts, _ = economy_govern(world, villages, market, ledger, 3, ruleset)
    _apply_village_mutations(villages, muts)
    assert int(villages["villages"]["v1"]["resources"]["wood"]) <= 10
    assert any(e.get("reason") == "spoilage" for e in muts.get("ledger_entries") or [])


def test_economy_report_written_canonical(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "world_config.json").write_text(canonical_dumps({"economy": {"report_every_ticks": 10}}) + "\n", encoding="utf-8")
    # run ticks to hit report cadence (default 10)
    for _ in range(11):
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    rep = wd / "reports" / "economy_10.json"
    assert rep.exists()
    obj = json.loads(rep.read_text(encoding="utf-8"))
    assert rep.read_text(encoding="utf-8") == canonical_dumps(obj) + "\n"
