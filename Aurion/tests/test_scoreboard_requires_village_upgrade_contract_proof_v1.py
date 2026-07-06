from tools.scoreboard_verify import _required_reports_for_mode


def test_scoreboard_requires_village_upgrade_contract_proof_v1() -> None:
    req = _required_reports_for_mode(mode="ship")
    assert ("reports/village_upgrade_contract_proof.json", "village_upgrade_contract_proof_v1") in req
