from __future__ import annotations

from tools.scoreboard_verify import _required_reports_for_mode


def test_scoreboard_requires_ui_village_contract_proof_v1() -> None:
    req = list(_required_reports_for_mode(mode="ship"))
    assert ("reports/ui_village_contract_proof.json", "ui_village_contract_proof_v1") in req
