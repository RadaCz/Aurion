from __future__ import annotations


def test_scoreboard_requires_game_hero_economy_invariants_report_in_dev() -> None:
    from tools.scoreboard_verify import _required_reports_for_mode

    req = _required_reports_for_mode(mode="dev")
    assert ("reports/game_hero_economy_invariants.json", "game_hero_economy_invariants_v1") in req
