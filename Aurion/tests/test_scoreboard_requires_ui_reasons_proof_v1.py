from __future__ import annotations

from tools.scoreboard_verify import _required_reports_for_mode


def test_scoreboard_requires_ui_reasons_proof_v1():
    req = set(_required_reports_for_mode(mode="dev"))
    assert ("reports/ui_reasons_proof.json", "ui_reasons_proof_v1") in req
