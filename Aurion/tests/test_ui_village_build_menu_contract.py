from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui, pytest.mark.contract]

from pathlib import Path

from tests._ui_contract_sources import read_ui_sources

def test_ui_village_build_menu_contract() -> None:
    """Static contract for Travian-style slot build/upgrade UI."""

    repo_root = Path(__file__).resolve().parents[1]
    _html, combined = read_ui_sources(repo_root)

    # These strings are contract markers; they may live in HTML or moved stubs.
    assert "Build on slot" in combined, "missing Build on slot marker"
    assert "Upgrade on slot" in combined, "missing Upgrade on slot marker"

    assert "function _fixedSlotToBuilding" in combined
    assert "__selectedBuildSlot" in combined
