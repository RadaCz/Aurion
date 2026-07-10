"""Exactly one food building in the build UI (v711 Slice C).

v710 unified the NAMES (both keys read "Crop Field"); structurally the ring
still offered TWO food fields (farm + crop_field in FIELD_ORDER/BLD_ORDER).
crop_field is canonical; farm stays in the DATA as a hidden alias (engine
seeds write buildings.farm, store.js maxes the two for level display,
village.js keeps the id==="farm" field classification for legacy states) —
the build UI just never surfaces both.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _store_list(name: str) -> list[str]:
    src = (WEB / "js" / "store.js").read_text(encoding="utf-8")
    m = re.search(r"const %s = \[([^\]]*)\]" % name, src)
    assert m, f"{name} missing"
    return re.findall(r'"([\w-]+)"', m.group(1))


def test_build_ui_offers_exactly_one_food_field():
    for name in ("FIELD_ORDER", "BLD_ORDER"):
        ids = _store_list(name)
        food = [i for i in ids if i in ("farm", "crop_field")]
        assert food == ["crop_field"], f"{name} must offer exactly one food building, got {food}"


def test_farm_alias_survives_for_legacy_state():
    store = (WEB / "js" / "store.js").read_text(encoding="utf-8")
    assert "Math.max(Number(b.farm||0), Number(b.crop_field||0))" in store, \
        "legacy farm levels must still count via the alias max"
    village = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    assert 'id==="farm"' in village, "legacy farm keeps its field classification"
