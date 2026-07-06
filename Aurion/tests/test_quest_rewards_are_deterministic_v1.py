from __future__ import annotations

from game.mvp.questline_v1 import quest_rewards_v1


def test_quest_rewards_are_deterministic_v1() -> None:
    a = quest_rewards_v1("scan_tile")
    b = quest_rewards_v1("scan_tile")
    assert a == b
