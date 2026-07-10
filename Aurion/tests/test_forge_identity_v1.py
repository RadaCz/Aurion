"""One Forge identity (v710): the workshop building speaks with ONE name.

The single physical building (`workshop` key) had three player-facing names:
"Forge" (craft copy, building.workshop), "Research Lab" (village lab slot +
research locked screen) and "Workshop" (flow label). The player could not
connect "Build the Forge first" to any buildable slot. Canonical name:
Forge / Kovárna (owner-approved, ebbc78a). No catalog value may call the
building "Research Lab"/"Workshop" again.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _values(rel: str) -> list[tuple[str, str]]:
    src = (WEB / rel).read_text(encoding="utf-8")
    return re.findall(r'"([\w.\-]+)"\s*:\s*"((?:[^"\\]|\\.)*)"', src)


@pytest.mark.parametrize("catalog", ["i18n/en.js", "aurion_web_legacy_en"])
def test_en_catalog_has_single_forge_identity(catalog):
    rel = "en.js" if catalog.endswith("legacy_en") else catalog
    offenders = [(k, v) for k, v in _values(rel)
                 if "research lab" in v.lower() or re.search(r"\bbuild workshop\b", v.lower())]
    assert not offenders, f"the building is the Forge — rename these values: {offenders}"


@pytest.mark.parametrize("catalog", ["i18n/cs.js", "cs.js"])
def test_cs_catalog_has_single_forge_identity(catalog):
    offenders = [(k, v) for k, v in _values(catalog)
                 if "laborato" in v.lower()]
    assert not offenders, f"budova je Kovárna — přejmenuj tyto hodnoty: {offenders}"


def test_canonical_building_name_present():
    en = dict(_values("i18n/en.js"))
    cs = dict(_values("i18n/cs.js"))
    assert en.get("building.workshop") == "Forge"
    assert cs.get("building.workshop") == "Kovárna"
    assert "Forge" in en.get("village.labSlotLabel", "")
    assert "Kovárna" in cs.get("village.labSlotLabel", "")
