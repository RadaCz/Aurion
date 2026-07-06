from __future__ import annotations

from tools.scoreboard_verify import _required_reports_for_mode


def test_scoreboard_requires_game_hero_shard_economy_invariants_v1():
    req = set(_required_reports_for_mode(mode="dev"))
    assert (
        "reports/game_hero_shard_economy_invariants.json",
        "game_hero_shard_economy_invariants_v1",
    ) in req
