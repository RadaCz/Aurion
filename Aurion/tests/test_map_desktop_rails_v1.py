"""Fáze 1 — desktop rails around the map (kills the empty-void tell).

On >=1100px the fullscreen map host becomes a 3-column grid: operational
panels (filters/season left, mission/threat right) dock beside the square
grid instead of stacking above it and leaving dead backdrop on both sides.
Below 1100px the existing mobile column flow is untouched (M9-M13).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_material_css_defines_desktop_rail_grid():
    css = (WEB / "aurion-material.css").read_text(encoding="utf-8")
    m = re.search(r"@media\s*\(min-width:\s*1100px\)(.*?)(?:@media|\Z)", css, re.S)
    assert m, "material css must add a >=1100px desktop layer for the map"
    block = m.group(1)
    assert "map-grid-host-full" in block and "display:grid" in block.replace(" ", "")
    assert "grid-template-areas" in block, "rails are grid areas, not JS re-parenting"
    for area in ("filters", "mission", "threat", "map"):
        assert area in block, f"grid area '{area}' missing"


def test_legend_docks_outside_grid_in_fullscreen():
    """Legend must leave the grid wrap in fullscreen so it can take a rail slot."""
    js = (WEB / "js" / "world.js").read_text(encoding="utf-8")
    assert re.search(r"\(fullscreen\s*\?\s*detailZone\s*:\s*gridWrap\)\.appendChild\(renderMapLegend\(\)\)", js), (
        "fullscreen legend must append to the host (grid-area), non-fullscreen stays in gridWrap")
