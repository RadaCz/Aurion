from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui]

from pathlib import Path

from tests._ui_contract_sources import read_ui_sources

def test_ui_open_report_autoloads_replay_when_present() -> None:
    """UI contract: openReportById() autoloads replay when replay_ref.path exists."""

    root = Path(__file__).resolve().parents[1]
    _html, combined = read_ui_sources(root)

    assert "async function openReportById(" in combined
    assert "replay_ref.path" in combined
    assert "await loadReplay" in combined
