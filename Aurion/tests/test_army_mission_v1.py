from game.mvp.army_mission_v1 import build_army_mission


def _status(*, known=True, risk="low", recommended=5):
    return {
        "troops": {"militia": 10, "archer": 2},
        "target_deck": [{
            "id": "npc_-3_4", "tile": {"x": -3, "y": 4},
            "known": known, "risk": risk, "risk_band": risk,
            "travel_ticks": 7, "action_kind": "raid" if known else "scout",
            "recommended_troops": {"militia": recommended},
            "loot_estimate": {"wood": 20},
        }],
        "squad_gear": {"squad": {"gear_items": [{
            "unitgear_id": "unitgear/spear_t1", "unit_id": "spear_t1",
            "count": 2, "attack": 2, "defense": 2,
        }]}},
    }


def test_unknown_target_requires_scout():
    mission = build_army_mission(status=_status(known=False), x=-3, y=4, militia=10)
    assert mission["decision"] == {
        "readiness": "scout", "expected_outcome": "unknown", "primary_action": "scout"}


def test_understrength_squad_requires_reinforcement():
    mission = build_army_mission(status=_status(recommended=8), x=-3, y=4, militia=4)
    assert mission["decision"]["readiness"] == "reinforce"
    assert mission["decision"]["primary_action"] == "train"


def test_ready_mission_joins_target_and_squad_truth():
    mission = build_army_mission(status=_status(), x=-3, y=4, militia=6, archer=1)
    assert mission["decision"]["readiness"] == "ready"
    assert mission["decision"]["expected_outcome"] == "favored"
    assert mission["target"]["travel_ticks"] == 7
    assert mission["target"]["loot_estimate"] == {"wood": 20}
    assert mission["squad"]["selected"] == {"militia": 6, "archer": 1}
    assert mission["squad"]["gear_delta"] == {"attack": 2, "defense": 2}
    # Phase 2 v4 (2026-07-31): archer atk 3000 -> 2000 (owner's matched-budget
    # fix). Recompute: 6 militia (2) + 1 archer (2) + gear (+2) = 16 attack.
    assert mission["squad"]["attack"] == 16
    assert mission["squad"]["defense"] == 9


def test_selection_is_capped_to_home_truth():
    mission = build_army_mission(status=_status(), x=-3, y=4, militia=999, archer=999)
    assert mission["squad"]["selected"] == {"militia": 10, "archer": 2}


def test_missing_target_never_invents_intel():
    mission = build_army_mission(status=_status(), x=99, y=99, militia=10)
    assert mission["target"]["known"] is False
    assert mission["target"]["loot_estimate"] == {}
    assert mission["decision"]["primary_action"] == "scout"


def test_combat_client_renders_server_mission_projection():
    src = open("aurion_web/js/combat.js", encoding="utf-8").read()
    assert "/api/game/army/mission?" in src
    assert 'data-testid="army-mission-preview"' in src
    assert 'data-testid="army-mission-readiness"' in src
    assert 'data-testid="army-mission-gear"' in src
    assert 'data-mission-action=' in src
    assert 'rawMissionAction==="scout"' in src
    # CONTRACT art.5 (audit 2026-07-16 finding 3a): the old wiring swapped the
    # ONLY confirm into a tab-switch when the mission said "train" — the raid
    # became unlaunchable (player-decides violated). The modal now always
    # launches; training is a secondary CTA. Pin the NEW wiring:
    assert 'rawMissionAction==="train"' in src
    assert "combat.launchAnyway" in src
    assert 'data-testid="attack-modal-train-first"' in src
