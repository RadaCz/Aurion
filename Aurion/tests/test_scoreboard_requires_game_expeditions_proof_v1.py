from pathlib import Path

from tools.scoreboard_verify import _required_reports_for_mode


def test_scoreboard_requires_game_expeditions_proof_report():
    dev = _required_reports_for_mode(mode="dev")
    ship = _required_reports_for_mode(mode="ship")
    assert ("reports/game_expeditions_proof.json", "game_expeditions_proof_v1") in dev
    assert ("reports/game_expeditions_proof.json", "game_expeditions_proof_v1") in ship
