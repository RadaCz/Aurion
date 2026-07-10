"""The Forge (workshop) unlocks the tech tree (v710 — closes a REAL dead end).

Authority map, verified in code:
  - the village slot builds the `workshop` key (renderLabSlotPreview) — the
    owner-approved Kovárna/Forge (ebbc78a)
  - craft gates on `workshop` (squad_gear_projection workshop_ok)
  - the research UI lock gates on research_surface.has_lab which read ONLY the
    `research_lab` key — a building NO village slot builds
  -> the tech tree was permanently unreachable through the village UI: the
     research-locked hero CTA built the workshop, has_lab stayed false forever.

Fix: the ONE physical building (workshop/Forge) satisfies the lab gate —
has_lab reads max(research_lab, workshop). Read-time projection, golden-safe
(the engine's RESEARCH_START never gated on a building at all).
"""

from __future__ import annotations

import pytest

from game.mvp.research_surface_v1 import build_research_surface

pytestmark = [pytest.mark.product]


def test_workshop_satisfies_the_lab_gate():
    rs = build_research_surface(village_buildings={"workshop": 1}, research_done=[])
    assert rs["has_lab"] is True, "the built Forge/workshop must open the tech tree"
    assert rs["visible"] is True
    assert rs["lab_level"] >= 1


def test_research_lab_key_still_satisfies_the_gate():
    rs = build_research_surface(village_buildings={"research_lab": 2}, research_done=[])
    assert rs["has_lab"] is True
    assert rs["lab_level"] == 2


def test_no_building_still_locks():
    rs = build_research_surface(village_buildings={}, research_done=[])
    assert rs["has_lab"] is False


def test_higher_of_the_two_keys_wins():
    rs = build_research_surface(village_buildings={"workshop": 3, "research_lab": 1}, research_done=[])
    assert rs["lab_level"] == 3
