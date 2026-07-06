from tools.scoreboard_verify import _required_reports_for_mode


def test_scoreboard_requires_game_gear_law_proof_v1() -> None:
    req = _required_reports_for_mode(mode="dev")
    assert ("reports/game_gear_law_proof.json", "game_gear_law_proof_v1") in req
