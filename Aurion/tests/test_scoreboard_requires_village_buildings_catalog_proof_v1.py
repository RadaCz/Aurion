from __future__ import annotations

from tools.scoreboard_verify import _required_reports_for_mode


def test_scoreboard_requires_village_buildings_catalog_proof_v1() -> None:
    req = list(_required_reports_for_mode(mode="ship"))
    assert (
        "reports/village_buildings_catalog_proof.json",
        "village_buildings_catalog_proof_v1",
    ) in req
