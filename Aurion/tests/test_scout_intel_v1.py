"""Scout intel (v647): strategic decision output + fog-of-war + determinism."""

from game.mvp.scout_intel_v1 import build_scout_intel


def _tile(occupied=None, **kw):
    t = {"x": 5, "y": 0, "terrain_type": "forest", "resources": {"wood": 100, "food": 40}}
    if occupied is not None:
        t["occupied_by"] = occupied
    t.update(kw)
    return t


def test_scouted_camp_gives_risk_and_recommended_troops():
    intel = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=True,
                              defender={"troops": {"militia": 2}}, player_militia=6)
    assert intel["schema"] == "scout_intel_v1"
    assert intel["target_type"] == "npc_camp"
    assert intel["defense_estimate"]["tier"] == "weak"
    assert intel["risk"] == "low"
    assert intel["recommended_troops"]["militia"] >= 1
    assert intel["recommended_action"] == "raid"
    assert "wood" in intel["possible_loot"]


def test_scout_loot_estimate_matches_engine_share():
    """Scout's possible_loot is a promise the raid must keep: it must reflect the engine's
    loot share (~20% of the camp's stock), not the old 30% that overpromised vs. reality."""
    intel = build_scout_intel(
        tile=_tile(occupied="npc_village_0", resources={"wood": 1000, "clay": 1000}),
        scouted=True, defender={"troops": {"militia": 2}}, player_militia=6)
    loot = intel["possible_loot"]
    assert loot.get("wood") == 200, f"expected ~20% of 1000 stock, got {loot.get('wood')} (30% overpromises)"
    assert loot.get("clay") == 200, f"expected ~20% of 1000 stock, got {loot.get('clay')}"


def test_strong_defender_is_high_risk_and_train_more():
    intel = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=True,
                              defender={"troops": {"militia": 30}}, player_militia=3)
    assert intel["risk"] == "high"
    assert intel["recommended_action"] == "train_more"


def test_empty_tile_recommends_explore_when_scouted():
    intel = build_scout_intel(tile=_tile(), scouted=True, defender=None, player_militia=5)
    assert intel["target_type"] == "empty_tile"
    assert intel["risk"] == "none"
    assert intel["recommended_action"] == "explore"


def test_occupied_but_no_defense_data_is_unknown_not_invented():
    intel = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=True,
                              defender=None, player_militia=5)
    assert intel["risk"] == "unknown"
    assert intel["recommended_action"] == "scout"
    assert intel["defense_estimate"]["tier"] == "unknown"


def test_deterministic():
    a = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=True,
                          defender={"troops": {"militia": 4}}, player_militia=6)
    b = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=True,
                          defender={"troops": {"militia": 4}}, player_militia=6)
    assert a == b


def test_scouted_target_has_target_flavor_with_hook():
    intel = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=True,
                              defender={"troops": {"militia": 2}}, player_militia=6)
    tf = intel.get("target_flavor") or {}
    assert tf.get("title") and tf.get("hook")
    assert "payoff" in tf or "threat" in tf


def test_unscouted_target_flavor_is_generic_no_exact_loot():
    import json
    intel = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=False,
                              defender={"troops": {"militia": 99}}, player_militia=5)
    tf = intel.get("target_flavor") or {}
    assert "Unknown" in str(tf.get("title") or "")
    blob = json.dumps(tf)
    assert "99" not in blob
