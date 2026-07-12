"""P4 (owner directive 2026-07-12): raid headlines against a REAL player
leaked the raw village id ("v_007"), not their village's name.

`test_combat_headline_target_name_v1.py` fixed the NPC-camp case
(threat_name_for). A raid against another PLAYER's village goes through the
same `_build_combat_outcome` but had no equivalent: `_combat_target_display`
returned the raw target id unchanged whenever it did not start with "npc_" —
so "Victory: v_007 broken" would show a bare internal id where "Victory:
Ashen Hold broken" belongs. There is no threat-name generator for real
players (that would misname someone's actual home) — the fix uses their own
chosen village name instead, resolved via the same `villages` lookup this
function already uses for NPC coordinates.
"""

from __future__ import annotations

from game.mvp.player_feed_v1 import _build_combat_outcome, build_player_feed


def test_combat_outcome_uses_the_real_village_name_for_a_player_target():
    r = {"to": "v_007", "loot": {"wood": 1}, "attacker_losses": {}, "survivors": {"militia": 4}}
    co = _build_combat_outcome(r, pid="p1", won=True, lost=False, target_name="Ashen Hold")
    assert "Ashen Hold" in co["headline"]
    assert "v_007" not in co["headline"]


def test_combat_outcome_falls_back_to_raw_id_without_a_name():
    r = {"to": "v_007", "loot": {"wood": 1}, "attacker_losses": {}, "survivors": {"militia": 4}}
    co = _build_combat_outcome(r, pid="p1", won=True, lost=False)
    assert "v_007" in co["headline"]


def test_build_player_feed_resolves_rival_village_name_via_villages_lookup():
    reports = [{"kind": "battle", "attacker_id": "p1", "winner": "ATTACKER", "to": "v_007",
                "loot_total": 5, "resolve_tick": 22, "id": "b1"}]
    villages = {"v_007": {"x": 3, "y": 0, "name": "Ashen Hold"}}
    feed = build_player_feed(events=[], reports_recent=reports, player_id="p1",
                              owned_village_ids=["v_001"], limit=15, villages=villages)
    raid = next(it for it in feed if it["kind"] == "RAID_RESULT")
    headline = raid["combat_outcome"]["headline"]
    assert "Ashen Hold" in headline
    assert "v_007" not in headline


def test_npc_camp_headline_still_prefers_threat_name_over_a_stray_name_field():
    """Defensive: if an NPC village doc ever carries a "name" key, the
    deterministic threat name must still win — never mix the two paths."""
    from game.mvp.target_deck_v1 import threat_name_for

    r = {"to": "npc_village_0", "loot": {"wood": 1}, "attacker_losses": {}, "survivors": {"militia": 4}}
    co = _build_combat_outcome(r, pid="p1", won=True, lost=False, target_x=5, target_y=0,
                               target_name="Some Stray Name")
    expected_name = threat_name_for("npc_camp_5_0", "npc_camp")
    assert expected_name in co["headline"]
    assert "Some Stray Name" not in co["headline"]
