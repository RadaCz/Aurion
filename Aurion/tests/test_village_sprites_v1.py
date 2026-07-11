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


def test_village_prefers_stylized_sprites_with_ghost_state():
    js = _read("js/village.js")
    art = js.split("function interiorBuildingArt", 1)[1].split("\nfunction ", 1)[0]
    assert "stylizedBuildingSpriteSvg" in art, "stylized sprites take precedence"
    assert "interior-art-ghost" in art, "empty slot renders the pale ghost"
    slot = js.split("function buildVillageSlot", 1)[1].split("\nfunction ", 1)[0]
    assert "useInteriorArt?interiorBuildingArt(id, lv)" in slot.replace("  ", " ") or \
        "interiorBuildingArt(id, 0)" in slot or "interiorBuildingArt(id,lv)" in slot.replace(" ", ""), \
        "unbuilt center slots must use the ghost sprite, not the emoji fallback"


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


def test_lab_preview_uses_workshop_ghost():
    js = _read("js/village.js")
    fn = js.split("function renderLabSlotPreview", 1)[1].split("\nfunction ", 1)[0]
    assert "stylizedBuildingSpriteSvg" in fn and "lab-cta-icon" not in fn, \
        "the build-the-Forge slot shows the ghost Forge, not an emoji"
