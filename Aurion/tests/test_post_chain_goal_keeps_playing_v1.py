"""After the guided questline is fully cleared, the player_flow must NOT regress the goal.

Audit blocker #8: once quest_rail.all_complete is true, build_player_flow fell through to the
early-game branches and set the goal back to "Train militia ... for first raid" / "Send your
first raid" — the finished player was told to redo the tutorial's opening beat, and the
anti-farm strip removed the raid target action, so the post-chain board had no real next move.

Now all_complete pins an explicit ongoing "keep growing" objective and keeps a real raid target
(from the target deck) as the drivable, scene-opening primary action.
"""

from __future__ import annotations

from game.mvp.player_flow_v1 import build_player_flow


def _post_chain_status():
    return {
        "village_id": "v1",
        "village": {
            "id": "v1",
            "buildings": {"farm": 4, "lumberyard": 4, "clay_pit": 3, "iron_mine": 3,
                          "warehouse": 3, "barracks": 3, "workshop": 2, "market": 1},
            "resources": {"wood": 800, "clay": 600, "iron": 600, "crop": 700},
            "villagers": {"total": 60},
        },
        "troops": {"militia": 25},
        "quest_rail": {"all_complete": True, "first_combat_done": True},
        "target_deck": [{
            "action": {"api": "/api/game/quick/attack", "payload": {"x": 3, "y": 3}},
            "action_kind": "raid",
            "tile": {"x": 3, "y": 3},
        }],
    }


def _executable(actions):
    return [a for a in actions if a.get("api") and a.get("enabled") is not False]


def test_post_chain_goal_is_not_the_first_raid_regression():
    pf = build_player_flow(_post_chain_status(), player_id="p1")
    goal = pf.get("current_goal") or {}
    assert goal.get("id") == "keep_growing", (
        f"post-chain goal must be the ongoing objective, not an early-game regression; got {goal!r}"
    )
    label = str(goal.get("label") or "").lower()
    assert "first raid" not in label and "train militia" not in label, (
        f"post-chain goal label still regresses to the tutorial opening: {goal.get('label')!r}"
    )


def test_post_chain_keeps_a_real_raid_target_as_a_drivable_action():
    pf = build_player_flow(_post_chain_status(), player_id="p1")
    actions = pf.get("available_actions") or []
    targets = [a for a in actions if str(a.get("id", "")).startswith("target_")]
    assert targets, "all_complete must keep a raid/scout target action (anti-farm must not strip it)"
    # it must be executable (a real api the client can fire → opens the attack scene), not a dead hint.
    assert _executable(targets), f"the post-chain target action must be drivable; got {targets!r}"


def test_post_chain_primary_action_is_executable_not_a_dead_hint():
    pf = build_player_flow(_post_chain_status(), player_id="p1")
    actions = pf.get("available_actions") or []
    primary = next((a for a in actions if a.get("primary")), None)
    assert primary is not None, "post-chain board must have a primary action"
    assert primary.get("api") and primary.get("enabled") is not False, (
        f"post-chain primary must be a real drivable action, not a guidance-only chip; got {primary!r}"
    )
