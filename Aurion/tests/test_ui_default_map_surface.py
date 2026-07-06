from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui]

from pathlib import Path

from tests._ui_contract_sources import read_ui_sources

def test_ui_play_mode_defaults_to_map_and_renders_map() -> None:
    """PLAY mode must boot to Map and attempt to render it."""

    root = Path(__file__).resolve().parents[1]
    html, combined = read_ui_sources(root)

    # Must switch to Map tab in boot.
    assert "travianTab('map')" in combined or 'travianTab("map")' in combined

    # Must attempt to render the map in boot.
    assert "await refreshMap()" in combined
