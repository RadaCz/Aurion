"""Scout intel fog gate (v647): an UNSCOUTED tile must never leak exact defender values."""

import json

from game.mvp.scout_intel_v1 import build_scout_intel


def test_unscouted_tile_does_not_leak_exact_defense():
    secret = {"troops": {"militia": 99, "archer": 7}}
    intel = build_scout_intel(
        tile={"x": 5, "y": 0, "terrain_type": "forest", "occupied_by": "npc_village_0",
              "resources": {"wood": 100}},
        scouted=False, defender=secret, player_militia=5,
    )
    # No exact defender numbers anywhere in the output.
    blob = json.dumps(intel)
    assert "99" not in blob and "7" not in blob.replace('"x": 5', "").replace('"y": 0', "")
    assert intel["defense_estimate"].get("confidence") == "unscouted"
    assert "known_units" not in intel["defense_estimate"]
    assert intel["risk"] in ("unknown", "none")


def test_scouted_tile_may_reveal_known_units():
    intel = build_scout_intel(
        tile={"x": 5, "y": 0, "occupied_by": "npc_village_0", "resources": {}},
        scouted=True, defender={"troops": {"militia": 2}}, player_militia=6,
    )
    assert intel["defense_estimate"].get("confidence") == "scouted"
    assert intel["defense_estimate"].get("known_units") == {"militia": 2}
