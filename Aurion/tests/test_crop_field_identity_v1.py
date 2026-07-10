"""One food-building identity (v710): Crop Field / Pole, never "Farm".

buildings config carries BOTH `farm` and `crop_field` for the same thing; the
API already canonicalizes farm->crop_field (_quick_build_id) and quest logic
aliases the keys (building_level). Only the COPY still spoke both names —
"Build Farm" tasks next to "Crop Field #2" slots. Canonical player name:
Crop Field (EN) / Pole (CS). The raid-targets feature ("Farm list",
farmList.*) is Travian terminology for repeat raid targets, NOT the building —
it stays.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"
_PAIR = re.compile(r'"([\w.-]+)"\s*:\s*"((?:[^"\\]|\\.)*)"')


def _values(rel: str) -> list[tuple[str, str]]:
    return _PAIR.findall((WEB / rel).read_text(encoding="utf-8"))


@pytest.mark.parametrize("rel", ["i18n/en.js", "en.js"])
def test_en_building_is_crop_field_everywhere(rel):
    offenders = [(k, v) for k, v in _values(rel)
                 if re.search(r"\bfarm\b", v, re.I) and not k.startswith("farmList.")]
    assert not offenders, f"the building is the Crop Field — rename: {offenders}"


@pytest.mark.parametrize("rel", ["i18n/cs.js", "cs.js"])
def test_cs_building_is_pole_everywhere(rel):
    offenders = [(k, v) for k, v in _values(rel)
                 if re.search(r"\bfarm(a|u|y|ě|ou)?\b", v, re.I) and not k.startswith("farmList.")]
    assert not offenders, f"budova je Pole — přejmenuj: {offenders}"


def test_canonical_names_agree():
    en = dict(_values("i18n/en.js"))
    cs = dict(_values("i18n/cs.js"))
    assert en.get("building.farm") == en.get("building.crop_field") == "Crop Field"
    assert cs.get("building.farm") == cs.get("building.crop_field") == "Pole"
