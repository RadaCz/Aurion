from tools.scoreboard_verify import _ship_required_objectives_v1


def test_ship_requires_loot_use_contract_ok_v1():
    req = _ship_required_objectives_v1()
    assert "loot_use_contract_ok" in req
