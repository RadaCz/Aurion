from __future__ import annotations


def test_scoreboard_requires_game_gear_economy_pacing_report_v1() -> None:
    from tools.scoreboard_verify import _required_reports_for_mode

    req = _required_reports_for_mode(mode="dev")
    assert ("reports/game_gear_economy_pacing_report.json", "game_gear_economy_pacing_report_v1") in req
