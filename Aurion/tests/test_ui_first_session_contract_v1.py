from __future__ import annotations

import json
from pathlib import Path

from tools.ui_first_session_contract_v1 import run_contract


def test_ui_first_session_contract_passes_v1(tmp_path: Path) -> None:
    doc = run_contract(report_dir=tmp_path / "reports")

    assert doc["schema"] == "ui_first_session_contract_v1"
    assert doc["verdict"] == "UI_FIRST_SESSION_CONTRACT_PASS"
    assert doc["ok"] is True
    assert doc["ui_first_session_score"] >= 90
    assert doc["failed_checks"] == []
    assert (tmp_path / "reports" / "ui_first_session_contract.json").exists()
    assert (tmp_path / "reports" / "ui_first_session_contract.md").exists()
    assert (tmp_path / "reports" / "ui_first_session_contract.html").exists()


def test_ui_first_session_contract_has_player_steps_and_meaning_v1(tmp_path: Path) -> None:
    doc = run_contract(report_dir=tmp_path / "reports")
    raw = json.loads((tmp_path / "reports" / "ui_first_session_contract.json").read_text(encoding="utf-8"))

    required = raw["required_player_steps"]
    for step in ("start", "open_village", "open_map", "open_reports", "read_report_next_hint"):
        assert step in required

    checks = raw["checks"]
    assert len(checks) == 10
    for check in checks:
        assert check["ok"] is True
        assert check["points"] == 10
        assert check["player_meaning"]
        assert check["file"]
        assert check["missing"] == []
