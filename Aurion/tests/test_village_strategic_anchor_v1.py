"""Village as the strategic anchor — the dominant (fullscreen) village surfaces
what to build next (economy bottleneck + recommended building, click-to-focus)
and storage pressure, and highlights the recommended center building.

Reads existing status only (economy_pressure, building_effects, current_goal).
Static source + i18n contracts (aurion_web/ only).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_command_bar_reads_existing_status():
    src = _read("js/village.js")
    assert "function renderVillageCommandBar" in src
    assert "village-command-bar" in src
    # bottleneck + recommended come from economy_pressure; storage from resource_cap
    assert "economy_pressure" in src
    assert "function villageStoragePct" in src and "resource_cap" in src


def test_command_bar_mounted_in_fullscreen_village():
    src = _read("js/village.js")
    # the DOMINANT fullscreen path must render the command bar (was panel-only before)
    fs = src[src.index("if(fullscreen){"): src.index("if(fullscreen){") + 900]
    assert "renderVillageCommandBar()" in fs


def test_recommended_building_click_focuses_it():
    src = _read("js/village.js")
    assert "function villageFocusBuilding" in src
    assert 'data-testid="vcb-recommend"' in src
    assert "villageFocusBuilding(" in src
    # focus switches to the right view then selects the slot
    fi = src.index("function villageFocusBuilding")
    body = src[fi:fi + 320]
    assert "setVillageView" in body and "selectBuildingPlot" in body


def test_interior_highlights_recommended_center_building():
    # v718: the interior renders inside the merged scene; the single
    # quest-target highlight (center building or one field slot) survives.
    src = _read("js/village.js")
    ii = src.index("function renderMergedVillageView")
    body = src[ii:ii + 4200]
    assert "questTarget" in body and "slot-quest-target" in body


def test_storage_chip_is_gated_no_fake_numbers():
    src = _read("js/village.js")
    si = src.index("function villageStoragePct")
    body = src[si:si + 300]
    # returns null unless the backend actually gives a cap
    assert "if(cap<=0) return null" in body.replace(" ", "").replace("if(cap<=0)returnnull", "if(cap<=0) return null") \
        or "cap<=0" in body


def test_village_anchor_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    assert '"village.storagePct"' in en and '"village.storagePct"' in cs
