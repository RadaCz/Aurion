from __future__ import annotations


def test_ship_requires_game_gear_pacing_ok_v1() -> None:
    from tools.scoreboard_verify import _ship_required_objectives_v1

    req = _ship_required_objectives_v1()
    assert "game_gear_pacing_ok" in req
