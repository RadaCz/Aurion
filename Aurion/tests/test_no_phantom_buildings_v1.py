"""No phantom buildings in the UI (v711 Slice B).

Claim check (brief said "rally_point has a needs_rally_point reject"): FALSE —
no such reject exists anywhere. The real finding: store.js carried `market`
and `rally_point` as BUILDINGS (BLD map + CENTER_ORDER) with i18n names, but
the canonical catalog (game/content/villages/buildings_v1.json) knows neither,
no live render path draws their slots (renderCenterBuildingCards has zero
callers), and nothing requires them. The Market FEATURE (NPC trader modal)
stays — only the phantom BUILDING identity goes.

Guard: every building id on a UI build surface must exist in the canonical
catalog, and every `building.<id>` i18n name must name a real building.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _catalog_keys() -> set[str]:
    doc = json.loads((ROOT / "game" / "content" / "villages" / "buildings_v1.json")
                     .read_text(encoding="utf-8"))
    return set((doc.get("buildings") or doc).keys())


def _store_list(name: str) -> list[str]:
    src = (WEB / "js" / "store.js").read_text(encoding="utf-8")
    m = re.search(r"const %s = \[([^\]]*)\]" % name, src)
    assert m, f"{name} missing from store.js"
    return re.findall(r'"([\w-]+)"', m.group(1))


def test_ui_build_surfaces_only_name_catalog_buildings():
    catalog = _catalog_keys()
    village = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    ring = re.findall(r'"([\w-]+)"', re.search(r"const INTERIOR_RING = \[([^\]]*)\]", village).group(1))
    for surface, ids in (("BLD_ORDER", _store_list("BLD_ORDER")),
                         ("FIELD_ORDER", _store_list("FIELD_ORDER")),
                         ("CENTER_ORDER", _store_list("CENTER_ORDER")),
                         ("INTERIOR_RING", ring)):
        phantom = [i for i in ids if i not in catalog]
        assert not phantom, f"{surface} names buildings the catalog does not know: {phantom}"


def test_bld_map_has_no_phantom_entries():
    src = (WEB / "js" / "store.js").read_text(encoding="utf-8")
    m = re.search(r"const BLD = \{(.*?)\n\};", src, re.S)
    ids = re.findall(r"^\s*([\w-]+)\s*:\s*\{", m.group(1), re.M)
    catalog = _catalog_keys()
    phantom = [i for i in ids if i not in catalog]
    assert not phantom, f"BLD map names phantom buildings: {phantom}"


def test_no_orphan_building_i18n_names():
    catalog = _catalog_keys()
    for rel in ("i18n/en.js", "i18n/cs.js"):
        src = (WEB / rel).read_text(encoding="utf-8")
        keys = re.findall(r'"building\.([\w-]+)"', src)
        orphans = sorted({k.split(".")[0] for k in keys} - catalog)
        assert not orphans, f"{rel}: building.* names without a real building: {orphans}"


def test_no_rally_point_special_case_in_village():
    village = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    assert "rally_point" not in village, "no UI special-case for a building that does not exist"
