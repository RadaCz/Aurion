from tools.scoreboard_verify import _ship_required_objectives_v1


def test_ship_requires_game_expeditions_ok_objective():
    req = _ship_required_objectives_v1()
    assert "game_expeditions_ok" in req
