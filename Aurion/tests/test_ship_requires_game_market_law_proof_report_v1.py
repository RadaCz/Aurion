from tools.scoreboard_verify import _required_reports_for_mode


def test_ship_requires_game_market_law_proof_report_v1() -> None:
    req = _required_reports_for_mode(mode="ship")
    assert ("reports/game_market_law_proof.json", "game_market_law_proof_v1") in req
