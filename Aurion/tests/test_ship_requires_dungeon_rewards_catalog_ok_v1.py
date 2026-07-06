from tools.scoreboard_verify import _ship_required_objectives_v1


def test_ship_requires_dungeon_rewards_catalog_ok_v1():
    req = _ship_required_objectives_v1()
    assert "dungeon_rewards_catalog_ok" in req
