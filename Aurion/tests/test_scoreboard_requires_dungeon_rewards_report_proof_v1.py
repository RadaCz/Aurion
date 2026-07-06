from __future__ import annotations

from tools.scoreboard_verify import _required_reports_for_mode


def test_scoreboard_requires_dungeon_rewards_report_proof_v1():
    req = set(_required_reports_for_mode(mode="ship"))
    assert ("reports/dungeon_rewards_report_proof.json", "dungeon_rewards_report_proof_v1") in req
