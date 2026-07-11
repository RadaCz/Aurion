"""Battle report headlines showed the raw village id instead of the threat name.

game/mvp/player_feed_v1.py's _build_combat_outcome() built the headline from
`r.get("to")` directly — e.g. "Victory: npc_village_0 broken" — while every
other surface for the SAME target (map tile modal, target deck, scout intel)
shows the deterministic threat name (game/mvp/target_deck_v1.threat_name_for,
e.g. "Ironfang Marauders"). Found live: a real raid on a scouted NPC camp
produced "Victory: npc_village_0 broken" in the player feed, rendered in the
UI as "Village 0 camp broken" — inconsistent with the "Ironfang Marauders"
name shown on the map for the exact same tile, and on the highest-frequency
event in the game (every single raid result).

target_deck_v1 uses tile-based ids ("npc_camp_{x}_{y}"); battle reports only
carry a village-based id ("npc_village_0") plus x/y (resolved via the
`villages` lookup already used elsewhere in this function for the "Open
target on map" action). Reconstructing the tile-based id from those same x/y
coordinates makes threat_name_for() compute the SAME name both places
(deterministic: same id -> same name).
"""

from __future__ import annotations

from game.mvp.player_feed_v1 import _build_combat_outcome, build_player_feed
from game.mvp.target_deck_v1 import threat_name_for


def test_combat_outcome_uses_threat_name_when_coords_known():
    r = {"to": "npc_village_0", "loot": {"wood": 1}, "attacker_losses": {}, "survivors": {"militia": 4}}
    co = _build_combat_outcome(r, pid="p1", won=True, lost=False, target_x=5, target_y=0)
    expected_name = threat_name_for("npc_camp_5_0", "npc_camp")
    assert expected_name and expected_name in co["headline"]
    assert "npc_village_0" not in co["headline"]


def test_combat_outcome_falls_back_to_raw_id_without_coords():
    # Backward compatible: no coords available (e.g. villages lookup missed) ->
    # same old behavior, not a new failure mode.
    r = {"to": "npc_village_0", "loot": {"wood": 1}, "attacker_losses": {}, "survivors": {"militia": 4}}
    co = _build_combat_outcome(r, pid="p1", won=True, lost=False)
    assert "npc_village_0" in co["headline"]


def test_build_player_feed_resolves_threat_name_via_villages_lookup():
    reports = [{"kind": "battle", "attacker_id": "p1", "winner": "ATTACKER", "to": "npc_village_0",
                "loot_total": 5, "resolve_tick": 22, "id": "b1"}]
    villages = {"npc_village_0": {"x": 5, "y": 0}}
    feed = build_player_feed(events=[], reports_recent=reports, player_id="p1",
                              owned_village_ids=["v_001"], limit=15, villages=villages)
    raid = next(it for it in feed if it["kind"] == "RAID_RESULT")
    headline = raid["combat_outcome"]["headline"]
    expected_name = threat_name_for("npc_camp_5_0", "npc_camp")
    assert expected_name in headline
    assert "npc_village_0" not in headline
