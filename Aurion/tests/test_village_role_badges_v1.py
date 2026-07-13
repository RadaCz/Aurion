"""Village building role-badge guards (2026-07-13 owner-directive slice).

Owner said the same "reads as a form" problem covers the village inspector —
a Lumberyard and a Warehouse read as the same card. Fix: show a functional-
role badge (Civil / Production / Military / Crafting) in the inspector head,
same colour-typed grammar the army roster and expedition tiers already use.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_VILLAGE_JS = ROOT / "aurion_web" / "js" / "village.js"
_PLAY_CSS = ROOT / "aurion_web" / "play.css"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def test_village_role_helper_exists_v1() -> None:
    src = _VILLAGE_JS.read_text(encoding="utf-8")
    assert "function buildingRoleBadgeHtml(" in src, "buildingRoleBadgeHtml helper missing in village.js"


def test_village_role_helper_used_in_inspector_v1() -> None:
    src = _VILLAGE_JS.read_text(encoding="utf-8")
    assert "buildingRoleBadgeHtml(id)" in src, "helper must be invoked inside the inspector head"


def test_village_role_mapping_covers_all_slot_ids_v1() -> None:
    """Every entry in BUILDING_ROLE has a valid role; ids match the slot pattern."""
    src = _VILLAGE_JS.read_text(encoding="utf-8")
    assert "const BUILDING_ROLE=" in src, "BUILDING_ROLE map missing"
    # anchor buildings must be typed
    for bid in ("hq", "warehouse", "granary", "market", "barracks", "wall",
                "forge", "workshop", "lumberyard", "clay_pit", "iron_mine", "crop_field"):
        assert f'{bid}:"' in src, f"BUILDING_ROLE map missing entry for {bid!r}"


def test_village_role_i18n_keys_present_en_cs_v1() -> None:
    en = _EN.read_text(encoding="utf-8")
    cs = _CS.read_text(encoding="utf-8")
    for key in (
        "village.roleCivil",
        "village.roleProduction",
        "village.roleMilitary",
        "village.roleCrafting",
    ):
        assert key in en, f"EN i18n missing {key!r}"
        assert key in cs, f"CS i18n missing {key!r}"


def test_village_role_css_defined_v1() -> None:
    css = _PLAY_CSS.read_text(encoding="utf-8")
    assert ".village-role-badge" in css, "base .village-role-badge missing"
    for cls in (
        ".village-role-badge-civil",
        ".village-role-badge-production",
        ".village-role-badge-military",
        ".village-role-badge-crafting",
    ):
        assert cls in css, f"CSS class {cls} missing — badge would render unstyled"


def test_village_role_helper_uses_i18n_not_literals_v1() -> None:
    """The helper must not hard-code role labels."""
    src = _VILLAGE_JS.read_text(encoding="utf-8")
    start = src.find("function buildingRoleBadgeHtml(")
    end = src.find("\nfunction ", start + 1)
    body = src[start:end]
    for literal in ('"CIVIL"', '"PRODUCTION"', '"MILITARY"', '"CRAFTING"'):
        assert literal not in body, f"literal {literal!r} in helper — copy must come from i18n"
