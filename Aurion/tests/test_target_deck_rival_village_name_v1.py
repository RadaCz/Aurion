"""P4 (owner directive 2026-07-12): kill the ID-leak — rival villages must
show their real name, not a generic label.

Every village genuinely gets a real name at FOUND_VILLAGE ("{player}'s Hold"
by default, or whatever the player typed — tick_runner.py:6449/6690). But the
target deck (the map's "what to attack/scout next" ranking, the highest-
traffic surface for seeing another player) never read it: `build_target_deck`
only consumed id/owner_id/x/y/troops from each candidate and hardcoded every
non-NPC target's label to the generic string "Rival village" — one player's
"Ashen Hold" was indistinguishable from another's "Ironfang Keep" on the map,
NPC camps got real generated names (threat_name_for) while real players got
none at all. Fixed at the source (status_cli.py's candidate builder) and the
consumer (target_deck_v1.py's label/headline construction).
"""

from __future__ import annotations

from game.mvp.target_deck_v1 import build_target_deck


def _deck(cands, militia=6, scouted=None, home=(0, 0)):
    return build_target_deck(candidates=cands, player_militia=militia,
                             scouted_xy=set(scouted or []), home_xy=home)


def test_rival_village_with_a_real_name_shows_it_not_the_generic_label():
    deck = _deck([{"id": "v_007", "owner_id": "guest_00007", "x": 3, "y": 0,
                   "name": "Ashen Hold", "troops": {"militia": 2}}],
                 scouted=["3,0"])
    t = deck[0]
    assert t["kind"] == "rival_village"
    assert t["label"] == "Ashen Hold", (
        f"got {t['label']!r} — the real village name must win over the "
        "generic 'Rival village' placeholder"
    )
    assert t["headline"] == "Ashen Hold"


def test_rival_village_without_a_name_falls_back_honestly():
    """A legacy/edge-case village with no name must not crash or leak a raw id."""
    deck = _deck([{"id": "v_008", "owner_id": "guest_00008", "x": 4, "y": 0,
                   "name": "", "troops": {"militia": 1}}],
                 scouted=["4,0"])
    t = deck[0]
    assert t["label"] == "Rival village"
    assert "v_008" not in t["label"] and "v_008" not in t["headline"]


def test_npc_camp_naming_is_unaffected():
    """threat_name_for's NPC path must stay exactly as it was."""
    deck = _deck([{"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0,
                   "troops": {"militia": 2}}], scouted=["5,0"])
    t = deck[0]
    assert t["kind"] == "npc_camp"
    assert t["label"] in ("NPC camp", "Weak NPC camp")
    assert t["threat_name"], "NPC camps must keep their deterministic threat name"
