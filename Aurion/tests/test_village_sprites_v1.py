"""v720 phase 1 — stylized isometric sprites for HQ / Warehouse / Barracks.

The village must read as a game, not a wireframe: the three key buildings
render as warm isometric SVG sprites in the approved reference palette
(timber/stone walls, red or wooden roofs, thin dark outline, flag on the
HQ), with a parchment name plate under the building, a ghost state on an
empty slot and the existing level badge. Presentation only.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"

PHASE1 = ("hq", "warehouse", "barracks")
# approved reference palette (owner sample)
PALETTE = {
    "outline": "#5a4327",
    "roof_red": "#c85a37",
    "wood_wall": "#bd8a52",
    "stone_wall": "#bcb4a2",
    "hall_beam": "#cba06a",
    "flag": "#cc4433",
    "plate_bg": "#f0e6cc",
    "plate_frame": "#c9a86b",
    "plate_text": "#6b4f2a",
}


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_sprite_module_covers_phase1_in_palette():
    src = _read("js/building_sprites.js")
    for bid in PHASE1:
        assert f'{bid}:' in src, f"{bid} needs a stylized sprite"
    for name in ("outline", "roof_red", "wood_wall", "stone_wall", "hall_beam", "flag"):
        assert PALETTE[name] in src, f"palette colour {name} ({PALETTE[name]}) missing"
    hq = src.split("hq:", 1)[1].split("warehouse:", 1)[0]
    assert PALETTE["flag"] in hq, "the HQ carries the red flag"


def test_village_prefers_stylized_sprites_with_empty_marker_state():
    """R15 BLOK D update (2026-07-16): owner playtest showed "18 ghost
    slots drown 3 real buildings" — the ghost-sprite empty state was
    the loudest part of the composition. R15-D replaced it with a
    small decent marker ("+"). Contract now:
      * Built interior slots keep stylized sprites (this test still
        checks the precedence).
      * Empty interior slots use the empty-marker container, NOT the
        ghost sprite. `interiorBuildingArt` returns an
        `interior-art-empty` div for unbuilt.
    """
    js = _read("js/village.js")
    art = js.split("function interiorBuildingArt", 1)[1].split("\nfunction ", 1)[0]
    assert "stylizedBuildingSpriteSvg" in art, "stylized sprites take precedence for built slots"
    # R15-D: empty slots go through the empty branch, not the ghost class.
    assert "interior-art-empty" in art, "unbuilt slots render the R15-D empty container"
    assert "interior-art-ghost" not in art, (
        "R15-D contract: interior-art-ghost is retired. Empty slots use "
        "interior-art-empty + building-empty-marker; owner rule 'no ghost silhouette'."
    )
    slot = js.split("function buildVillageSlot", 1)[1].split("\nfunction ", 1)[0]
    # R15-D: buildVillageSlot renders empty marker for unbuilt interior slots.
    assert "building-empty-marker" in slot, (
        "R15-D contract: unbuilt interior slots carry building-empty-marker "
        "instead of the name plate. Owner rule: no floating labels without object."
    )


def test_parchment_name_plate_styled():
    css = _read("aurion-material.css")
    for name in ("plate_bg", "plate_frame", "plate_text"):
        assert PALETTE[name] in css, f"parchment plate colour {name} missing"
    assert "building-name-plate" in css
    js = _read("js/village.js")
    assert "building-name-plate" in js, "center buildings carry the parchment plate"


def test_script_registered_in_play_html():
    html = _read("play.html")
    assert "js/building_sprites.js" in html


# --- phase 2: remaining buildings + resource fields -------------------------
# Brief corrections (verify-first): scout_hut has NO village slot (nothing to
# draw); research_lab has no separate slot either — the Forge/workshop covers
# it, so the lab-preview slot renders the workshop ghost sprite.

PHASE2_CENTER = ("workshop", "wall")
PHASE2_FIELDS = ("lumberyard", "clay_pit", "iron_mine", "crop_field")


def test_phase2_sprites_cover_center_and_fields():
    src = _read("js/building_sprites.js")
    for bid in PHASE2_CENTER + PHASE2_FIELDS:
        assert f"{bid}:" in src, f"{bid} needs a stylized sprite"
    # every sprite must be visually distinct — its own body, not a shared alias
    for bid in PHASE2_CENTER + PHASE2_FIELDS:
        chunk = src.split(f"{bid}:", 1)[1][:200]
        assert "<svg" in chunk, f"{bid} must map to its own SVG"
    forge = src.split("workshop:", 1)[1].split("wall:", 1)[0]
    assert "#e0862e" in forge, "the forge mouth glows in the accent orange"


def test_fields_render_stylized_sprites_with_ghost():
    js = _read("js/village.js")
    fn = js.split("function fieldIllustrationSvg", 1)[1].split("\nfunction ", 1)[0]
    assert "stylizedBuildingSpriteSvg" in fn, "fields prefer the stylized sprites"
    assert "field-art-empty" in fn, "empty parcels keep the ghost state"
    css = _read("aurion-material.css")
    assert ".field-art-empty .sprite-v720" in css, "ghost dimming covers field sprites"


def test_lab_preview_uses_empty_marker_after_r16_opener():
    """R16 OPENER (2026-07-16) update: launcher-walk caught that the
    lab-preview slot still rendered `interior-art-ghost` after R15-D
    retired ghost silhouettes. Fixed by using the R15-D empty-marker
    contract (interior-art-empty container + building-empty-marker "+"
    + lab-cta-badge label). Old contract "ghost workshop sprite" replaced
    with the new one: empty marker + explicit build-the-Forge CTA badge."""
    js = _read("js/village.js")
    fn = js.split("function renderLabSlotPreview", 1)[1].split("\nfunction ", 1)[0]
    assert "interior-art-empty" in fn, (
        "R16 OPENER contract: renderLabSlotPreview must use interior-art-empty "
        "container (no ghost sprite). Current: " + fn[:200]
    )
    assert "building-empty-marker" in fn or "lab-empty-marker" in fn, (
        "R16 OPENER contract: renderLabSlotPreview must show an empty-marker "
        "'+' plate (owner rule R15-D: decent marker, not ghost silhouette)."
    )
    assert "lab-cta-badge" in fn, (
        "R16 OPENER contract: build-the-Forge slot keeps its lab-cta-badge "
        "label so players still know what would be built there."
    )
    assert "interior-art-ghost" not in fn, (
        "R16 OPENER regression: interior-art-ghost is retired per R15-D."
    )
