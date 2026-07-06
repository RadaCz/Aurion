from __future__ import annotations

import json
from pathlib import Path

from tools.report_journal_ui_contract_v1 import classify_report_journal_ui_verdict, run_contract


def test_report_journal_ui_contract_passes_v1(tmp_path: Path) -> None:
    doc = run_contract(report_dir=tmp_path / "reports")

    assert doc["schema"] == "report_journal_ui_contract_v1"
    assert doc["ok"] is True
    assert doc["verdict"] == "REPORT_JOURNAL_UI_CONTRACT_PASS"
    assert doc["report_journal_ui_score"] == 100
    assert doc["failed_checks"] == []
    assert doc["player_route"] == ["action", "report_journal", "replay_or_proof", "outcome_summary", "next_choice"]
    assert (tmp_path / "reports" / "report_journal_ui_contract.json").exists()
    assert (tmp_path / "reports" / "report_journal_ui_contract.md").exists()
    assert (tmp_path / "reports" / "report_journal_ui_contract.html").exists()


def test_report_journal_ui_contract_has_player_meaning_v1(tmp_path: Path) -> None:
    run_contract(report_dir=tmp_path / "reports")
    raw = json.loads((tmp_path / "reports" / "report_journal_ui_contract.json").read_text(encoding="utf-8"))

    assert len(raw["checks"]) == 10
    for check in raw["checks"]:
        assert check["ok"] is True
        assert check["points"] == 10
        assert check["player_meaning"]
        assert check["file"]
        assert check["missing"] == []

    names = {check["name"] for check in raw["checks"]}
    assert "reports_tab_is_primary_navigation" in names
    assert "replay_panel_is_replay_first" in names
    assert "telegram_reports_surface_keeps_parity" in names


def test_report_journal_ui_verdict_uses_failed_checks_v1() -> None:
    assert classify_report_journal_ui_verdict(100, []) == "REPORT_JOURNAL_UI_CONTRACT_PASS"
    assert classify_report_journal_ui_verdict(100, ["reports_tab_is_primary_navigation"]) == "REPORT_JOURNAL_UI_CONTRACT_FAIL"
    assert classify_report_journal_ui_verdict(80, []) == "REPORT_JOURNAL_UI_CONTRACT_FAIL"
