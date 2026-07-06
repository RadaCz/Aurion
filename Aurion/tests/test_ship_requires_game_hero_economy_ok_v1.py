from __future__ import annotations


def test_ship_required_objectives_include_game_hero_economy_ok() -> None:
    from tools.scoreboard_verify import _ship_required_objectives_v1

    req = _ship_required_objectives_v1()
    assert "game_hero_economy_ok" in req
