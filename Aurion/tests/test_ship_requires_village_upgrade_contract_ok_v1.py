from tools.scoreboard_verify import _ship_required_objectives_v1


def test_ship_requires_village_upgrade_contract_ok_v1() -> None:
    req = _ship_required_objectives_v1()
    assert "village_upgrade_contract_ok" in req
