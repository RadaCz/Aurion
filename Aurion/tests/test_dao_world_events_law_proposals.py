import pytest


from game.mvp.dao_guardrails import validate_proposal_guarded


def _base_patch_proposal() -> dict:
    return {
        "type": "PATCH_RULESET",
        "proposal_id": "p_events_1",
        "created_by": "p1",
        "votes": {"yes": [], "no": []},
        "payload": {"diff": {"world_params": {}}},
    }


def test_dao_world_events_allowed_ids_rejects_unknown() -> None:
    p = _base_patch_proposal()
    p["payload"]["diff"]["world_params"] = {
        "world_events_allowed_ids": ["BLOOD_MOON", "NOT_A_REAL_EVENT"],
    }
    with pytest.raises(ValueError):
        validate_proposal_guarded(proposal=p, now_tick=100, last_accepted_by_type={})


def test_dao_world_events_cycle_and_window_accepts_valid() -> None:
    p = _base_patch_proposal()
    p["payload"]["diff"]["world_params"] = {
        "world_events_enabled": 1,
        "world_events_cycle_ticks": 100,
        "world_events_allowed_ids": ["BLOOD_MOON", "HARVEST_FEST"],
        "world_events_window_start_offset_ticks": 0,
        "world_events_window_end_offset_ticks": 1000,
    }
    # must not raise
    validate_proposal_guarded(proposal=p, now_tick=100, last_accepted_by_type={})
