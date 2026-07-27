"""Guard: the guided "bold strike" raid CTA must never interpolate the literal "null" militia.

player_flow_v1.py's outmatched branch (a scouted target the deck classified NOT raid-ready)
builds a `target_raid` action whose payload OMITS "militia" — the client then sends the full
home army. `enrich_flow_action` mapped that to `flow.raid_target` ("⚔️ Raid ({x},{y}) with {n}
militia") with n=None, so a fresh guest saw the literal "⚔️ Raid (5,0) with null militia"
(observed live, faithful full-CTA drive 2026-07-26). Fix is label-only (no payload/combat change):
when the militia count is unknown, use the count-free `flow.raid_target_nocount` label instead.
"""

from clients.game_api.ui_labels import enrich_flow_action


def test_outmatched_raid_action_never_labels_null_militia():
    # The exact shape player_flow_v1.py:488 produces on the outmatched branch (no "militia" key).
    action = {
        "id": "target_raid", "api": "/api/game/quick/raid",
        "payload": {"x": 5, "y": 0}, "enabled": True, "primary": True,
    }
    enrich_flow_action(action)
    # It must NOT interpolate a None militia count into the "with {n} militia" template.
    assert action.get("label_key") == "flow.raid_target_nocount", (
        f"missing-militia raid must use the count-free label, got {action.get('label_key')!r}"
    )
    params = action.get("label_params") or {}
    assert params.get("n") is None and "n" not in params, (
        f"count-free raid label must carry no militia param, got {params!r}"
    )


def test_raid_action_with_militia_keeps_the_informative_count_label():
    # Regression: when militia IS present, keep the informative "with {n} militia" label.
    action = {
        "id": "target_raid", "api": "/api/game/quick/raid",
        "payload": {"x": 3, "y": 7, "militia": 4}, "enabled": True, "primary": True,
    }
    enrich_flow_action(action)
    assert action.get("label_key") == "flow.raid_target"
    assert (action.get("label_params") or {}).get("n") == 4
