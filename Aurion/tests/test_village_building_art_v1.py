"""v713 slice 3 — every village building reads visually distinct.

Brief claim corrected: interiorBuildingArt is NOT a generic token — it
already ships a hand-drawn SVG per interior building, the fields go
through sprite assets with per-type art classes, and every slot id has a
distinct bld-sil-* fallback silhouette (so identity survives even with no
sprite asset on disk). This guard locks that coverage so a new slot can't
ship as an anonymous box.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"

INTERIOR = ("hq", "warehouse", "barracks", "wall", "workshop")
FIELDS = ("lumberyard", "clay_pit", "iron_mine", "crop_field")


def test_every_interior_building_has_own_svg():
    js = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    fn = js.split("function interiorBuildingArt", 1)[1].split("\nfunction ", 1)[0]
    for bid in INTERIOR:
        assert f"{bid}:`<svg" in fn, f"{bid} must have its own silhouette SVG"


def test_every_slot_id_has_fallback_silhouette():
    css = (WEB / "play.css").read_text(encoding="utf-8")
    for bid in INTERIOR + FIELDS:
        assert f".bld-sil-{bid} " in css, f"{bid} needs a distinct fallback silhouette"


def test_slots_carry_the_art_class():
    js = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    fn = js.split("function buildVillageSlot", 1)[1]
    assert '"bld-sil-"+id' in fn.replace(" ", ""), \
        "every slot must carry its per-building art class"


def test_fields_render_typed_art_not_shared_token():
    js = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    fn = js.split("function fieldIllustrationSvg", 1)[1].split("\nfunction ", 1)[0]
    assert '"field-art-"+String(id)' in fn.replace(" ", ""), \
        "field art class must be derived from the building id"
