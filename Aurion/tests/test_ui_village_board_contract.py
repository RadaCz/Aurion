from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui, pytest.mark.contract]

from pathlib import Path

from tests._ui_contract_sources import read_ui_sources

def test_ui_village_board_contract() -> None:
    """Static UI contract: village board exists and build-at-slot is wired."""

    repo_root = Path(__file__).resolve().parents[1]
    html, combined = read_ui_sources(repo_root)

    assert 'id="villageBoardCard"' in html

    assert "function renderVillageBoard" in combined
    assert "const VILLAGE_INNER_SLOTS" in combined
    assert "function buildAtSlot" in combined or "async function buildAtSlot" in combined
