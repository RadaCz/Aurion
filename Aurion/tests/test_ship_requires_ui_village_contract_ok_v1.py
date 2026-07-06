from __future__ import annotations

from tools.scoreboard_verify import _ship_required_objectives_v1


def test_ship_requires_ui_village_contract_ok_v1() -> None:
    req = set(_ship_required_objectives_v1())
    assert "ui_village_contract_ok" in req
