from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.alliances import create_alliance, join_alliance, set_member_role, alliance_treasury_deposit, alliance_treasury_withdraw, alliance_objective_reward
from game.mvp.ledger import project_balance
from game.mvp.tick_runner import init_workdir


def test_alliance_roles_permissions(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    create_alliance(wd, player_id="p1", tag="ABC", name="Alpha")
    join_alliance(wd, player_id="p2", tag="ABC")
    with pytest.raises(Exception):
        set_member_role(wd, actor_id="p2", member_id="p1", role="member")
    res = set_member_role(wd, actor_id="p1", member_id="p2", role="officer")
    assert res["role"] == "officer"


def test_alliance_treasury_conservation(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    create_alliance(wd, player_id="p1", tag="ABC", name="Alpha")
    alliance_treasury_deposit(wd, player_id="p1", tag="ABC", amount={"gold": 5})
    alliance_treasury_withdraw(wd, actor_id="p1", tag="ABC", amount={"gold": 2})
    bal_all = project_balance(wd, "alliance:ABC").get("gold", 0)
    bal_p1 = project_balance(wd, "p1").get("gold", 0)
    assert int(bal_all) == 3
    assert int(bal_p1) == -3


def test_alliance_objective_rewards_go_through_ledger(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    create_alliance(wd, player_id="p1", tag="ABC", name="Alpha")
    alliance_objective_reward(wd, tag="ABC", objective_id="obj1", amount={"gold": 4})
    bal_all = project_balance(wd, "alliance:ABC").get("gold", 0)
    assert int(bal_all) == 4
