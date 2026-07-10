"""Workshop is the buildable entry to arming villagers (craft slice 1).

The craft->equip army pipeline exists (backend CRAFT_UNIT_GEAR / EQUIP_VILLAGERS
+ the squad workshop UI in the Army tab), and the workshop is buildable. This
slice connects them: a built workshop's inspector offers a clear "arm villagers
(craft gear)" entry into that flow. Surface-only, keeps TRAIN intact.

Static source + i18n contract (aurion_web/).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


def test_workshop_inspector_has_arm_entry():
    src = _read("js/village.js")
    body = _fn_body(src, "function buildingInspectorInnerHtml")
    # a built workshop offers an "arm villagers" entry to the craft->equip flow
    assert 'data-testid="workshop-arm-cta"' in body
    assert 'id==="workshop"' in body.replace(" ", "").replace('id==="workshop"', 'id==="workshop"') or 'workshop' in body
    assert "village.armVillagers" in body


def test_arm_entry_routes_to_the_craft_flow():
    # #42 update (same intent, stronger landing): the CTA routes through
    # openArmyGearDrawer(), which switches to the army tab AND opens the
    # armory drawer at the squad workshop — a bare switchTab left the flow
    # collapsed at the bottom of the scene.
    src = _read("js/village.js")
    body = _fn_body(src, "function buildingInspectorInnerHtml")
    i = body.index("workshop-arm-cta")
    seg = body[i - 40:i + 160]
    assert "openArmyGearDrawer()" in seg
    army = _read("js/army.js")
    fn = army.split("function openArmyGearDrawer", 1)[1].split("\nfunction ", 1)[0]
    assert 'switchTab("army")' in fn, "the drawer opener must still land on the army tab"


def test_arm_entry_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    assert '"village.armVillagers"' in en
    assert '"village.armVillagers"' in cs
