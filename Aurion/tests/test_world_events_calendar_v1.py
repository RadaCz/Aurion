from __future__ import annotations

from copy import deepcopy


def _mk_world() -> dict:
    return {
        "schema": "world_v5",
        "tick": 0,
        "params": {
            "world_events_enabled": 1,
            "world_events_calendar_enabled": 1,
            "world_events_cycle_ticks": 10,
            "world_events_allowed_ids": [
                "BLOOD_MOON",
                "HARVEST_FEST",
                "SHADOW_MARKET",
                "FORTRESS_WEEK",
            ],
            "world_events_window_start_offset_ticks": 0,
            "world_events_window_end_offset_ticks": 99,
        },
        "season": {"season_id": "S1", "start_tick": 0, "length_ticks": 100},
    }


def test_event_calendar_snapshot_is_deterministic() -> None:
    from game.mvp.world_events_v1 import build_event_calendar_v1

    w1 = _mk_world()
    w2 = _mk_world()
    c1 = build_event_calendar_v1(w1)
    c2 = build_event_calendar_v1(w2)
    assert c1 == c2


def test_calendar_freezes_midseason_param_changes() -> None:
    from game.mvp.world_events_v1 import build_event_calendar_v1, get_active_event

    w = _mk_world()
    cal = build_event_calendar_v1(w)
    assert isinstance(cal, dict)
    w["season"]["event_calendar_v1"] = deepcopy(cal)

    # Pick a tick well inside the window.
    ev0 = get_active_event(w, tick=25)
    assert isinstance(ev0, dict)
    eid0 = ev0.get("event_id")
    assert isinstance(eid0, str) and eid0

    # Mid-season, DAO changes allowed ids. Calendar must keep the same event.
    w["params"]["world_events_allowed_ids"] = ["BLOOD_MOON"]
    ev1 = get_active_event(w, tick=25)
    assert isinstance(ev1, dict)
    assert ev1.get("event_id") == eid0
