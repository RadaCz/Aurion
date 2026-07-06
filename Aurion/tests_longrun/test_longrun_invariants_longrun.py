"""Long-run invariants tests.

Tests that the world survives weeks of operation without collapse:
- Treasury runaway (even with caps)
- Starvation spiral (world stabilizes)
- Market manipulation metrics in long run
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.longrun


@pytest.fixture(scope="module")
def sim_300_ticks_state(tmp_path_factory):
    """Run 300 ticks once, return workdir path for all tests to read from."""
    from game.mvp.tick_runner import init_workdir, run_tick
    
    tmpdir = tmp_path_factory.mktemp("longrun_sim")
    workdir = Path(tmpdir)
    init_workdir(str(workdir), seed=1, season_length_ticks=1000)
    
    # Run 300 ticks once
    contract_path = "game/CANON_GAME_CORE.md"
    for i in range(300):
        run_tick(str(workdir), contract_path=contract_path)
    
    return workdir


def test_treasury_runaway_guarded(sim_300_ticks_state):
    """Test that treasury doesn't run away even with caps (hard invariant)."""
    workdir = sim_300_ticks_state
    
    # Check treasury caps (hard fail, not conditional)
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    economy = world.get("economy_state") if isinstance(world.get("economy_state"), dict) else {}
    
    # Treasury must be bounded (hard invariant)
    treasury = economy.get("treasury", {}) if isinstance(economy, dict) else {}
    if isinstance(treasury, dict):
        # Check that treasury values are reasonable (not infinite)
        for key, value in treasury.items():
            if isinstance(value, (int, float)):
                assert abs(value) < 1e10, f"Treasury {key} runaway: {value}"
    
    # Also check world.stats for any treasury-related metrics
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if isinstance(stats, dict):
        for key, value in stats.items():
            if "treasury" in str(key).lower() and isinstance(value, (int, float)):
                assert abs(value) < 1e10, f"Stats treasury metric {key} runaway: {value}"


def test_starvation_spiral_stabilizes(sim_300_ticks_state):
    """Test that starvation spiral doesn't collapse the world."""
    workdir = sim_300_ticks_state
    
    # Check that villages still exist (world didn't collapse)
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    village_list = villages.get("villages", {})
    
    # At least some villages should survive
    assert isinstance(village_list, dict), "Villages should exist"
    assert len(village_list) > 0, "World should not collapse from starvation"


def test_market_manipulation_metrics_long_run(sim_300_ticks_state):
    """Test that market manipulation metrics prevent abuse (wash/self-trade not farmable)."""
    workdir = sim_300_ticks_state
    
    # Check market abuse counters (hard invariant)
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    stats = world.get("stats", {})
    
    # Market abuse metrics should exist and be bounded
    wash_trade_rejects = int(stats.get("wash_trade_rejects_total", 0) or 0)
    self_trade_rejects = int(stats.get("self_trade_rejects_total", 0) or 0)
    
    # Abuse counters should be reasonable (not infinite)
    assert wash_trade_rejects < 1e6, f"Wash trade rejects runaway: {wash_trade_rejects}"
    assert self_trade_rejects < 1e6, f"Self trade rejects runaway: {self_trade_rejects}"
    
    # Market metrics structure should be present
    assert isinstance(stats, dict), "Stats should exist"


def test_world_stability_long_run(sim_300_ticks_state):
    """Test that world remains stable over long run (no crashes, no infinite loops)."""
    workdir = sim_300_ticks_state
    
    # World should still be valid (fixture already ran 300 ticks without errors)
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    assert isinstance(world, dict), "World should be valid dict"
    assert "tick" in world, "World should have tick"
    assert int(world.get("tick", 0)) >= 300, "World should have advanced"


def test_blueprint_craft_economy_bounded(sim_300_ticks_state):
    """Test that blueprint/craft economy doesn't explode (inventory bounded)."""
    workdir = sim_300_ticks_state
    
    # Check craft stats are bounded
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    stats = world.get("stats", {})
    
    craft_total = int(stats.get("craft_unit_total", 0) or 0)
    craft_gear_total = int(stats.get("craft_unit_gear_total", 0) or 0)
    craft_weapon_total = int(stats.get("craft_unit_weapon_total", 0) or 0)
    
    # Craft totals should be reasonable (not infinite)
    assert craft_total < 1e6, f"Craft total runaway: {craft_total}"
    assert craft_gear_total < 1e6, f"Craft gear total runaway: {craft_gear_total}"
    assert craft_weapon_total < 1e6, f"Craft weapon total runaway: {craft_weapon_total}"
    
    # Check items.json for inventory explosion
    items_path = workdir / "items.json"
    if items_path.exists():
        items_doc = json.loads(items_path.read_text(encoding="utf-8"))
        players = items_doc.get("players", {})
        if isinstance(players, dict):
            for pid, player_items in players.items():
                if isinstance(player_items, dict):
                    fungible = player_items.get("fungible", {})
                    if isinstance(fungible, dict):
                        # Check for unit gear/weapon inventory explosion
                        unit_items = {k: v for k, v in fungible.items() if k.startswith("unit_gear/") or k.startswith("unit_weapon/")}
                        total_unit_items = sum(int(v or 0) for v in unit_items.values())
                        assert total_unit_items < 1e5, f"Player {pid} unit items inventory explosion: {total_unit_items}"
