"""Army role-badge guard tests (2026-07-13 owner-directive slice).

Owner said Aurion has real depth but reads as a form — army roster shows
three homogeneous unit cards with a muted subtitle instead of a visible
strategic type. `unitRoleBadgeHtml` renders one colour-typed badge per
unit so the strategic role (Frontline / Ranged / Scout) leads the card.

These are guards for the presentation contract:
  - the JS helper exists in aurion_web/js/army.js
  - it's called from both the roster and the squad-selection panel
  - i18n keys are mirrored in EN + CS with no literals in JS
  - CSS classes exist for all three unit types
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_ARMY_JS = ROOT / "aurion_web" / "js" / "army.js"
_PLAY_CSS = ROOT / "aurion_web" / "play.css"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def test_army_role_badge_helper_exists_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    assert "function unitRoleBadgeHtml(" in src, "unitRoleBadgeHtml helper missing in army.js"


def test_army_role_badge_used_in_roster_and_squad_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    # roster card and squad-selection card should both call the helper.
    assert src.count("unitRoleBadgeHtml(") >= 3, (
        "unitRoleBadgeHtml must be called from at least one helper definition "
        "plus two rendering sites (roster + squad panel)"
    )


def test_army_role_badge_i18n_keys_present_en_cs_v1() -> None:
    en = _EN.read_text(encoding="utf-8")
    cs = _CS.read_text(encoding="utf-8")
    for key in ("army.roleBadgeMilitia", "army.roleBadgeArcher", "army.roleBadgeScout"):
        assert key in en, f"EN i18n missing role-badge key {key!r}"
        assert key in cs, f"CS i18n missing role-badge key {key!r}"


def test_army_role_badge_css_defined_v1() -> None:
    css = _PLAY_CSS.read_text(encoding="utf-8")
    assert ".army-role-badge{" in css or ".army-role-badge " in css, "base .army-role-badge missing"
    for cls in (".army-role-badge-militia", ".army-role-badge-archer", ".army-role-badge-scout"):
        assert cls in css, f"CSS class {cls} missing — badge would render unstyled"


def test_army_role_badge_helper_uses_i18n_not_literals_v1() -> None:
    """The helper must not hard-code 'FRONTLINE' / 'RANGED' / 'SCOUT'."""
    src = _ARMY_JS.read_text(encoding="utf-8")
    # extract the helper body
    start = src.find("function unitRoleBadgeHtml(")
    end = src.find("\nfunction ", start + 1)
    body = src[start:end]
    for literal in ("FRONTLINE", "RANGED", '"SCOUT"'):
        assert literal not in body, f"literal {literal!r} in helper — copy must come from i18n"
