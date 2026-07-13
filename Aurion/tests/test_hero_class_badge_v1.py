"""Hero class-badge guards (2026-07-13 visibility-of-depth arc).

Owner directive: existing depth reads as a form. The hero's class
(warrior / rogue / mage) is real state (see game/alpha/heroes.py
ALLOWED_CLASSES) that the commander bar never surfaced. Fix: show a
class badge next to the "Commander" title, same colour-typed grammar
the army roster / expedition tiers / village inspector already use.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_ARMY_JS = ROOT / "aurion_web" / "js" / "army.js"
_PLAY_CSS = ROOT / "aurion_web" / "play.css"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def test_hero_class_badge_helper_exists_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    assert "function heroClassBadgeHtml(" in src, "heroClassBadgeHtml helper missing"


def test_hero_class_badge_wired_in_commander_bar_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    assert "heroClassBadgeHtml(hero)" in src, "helper must be invoked in commander bar render"


def test_hero_class_i18n_keys_present_en_cs_v1() -> None:
    en = _EN.read_text(encoding="utf-8")
    cs = _CS.read_text(encoding="utf-8")
    for key in ("army.heroClassWarrior", "army.heroClassRogue", "army.heroClassMage"):
        assert key in en, f"EN i18n missing {key!r}"
        assert key in cs, f"CS i18n missing {key!r}"


def test_hero_class_badge_css_defined_v1() -> None:
    css = _PLAY_CSS.read_text(encoding="utf-8")
    assert ".hero-class-badge" in css, "base .hero-class-badge missing"
    for cls in (
        ".hero-class-badge-warrior",
        ".hero-class-badge-rogue",
        ".hero-class-badge-mage",
    ):
        assert cls in css, f"CSS class {cls} missing — badge would render unstyled"


def test_hero_class_helper_uses_i18n_not_literals_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    start = src.find("function heroClassBadgeHtml(")
    end = src.find("\nfunction ", start + 1)
    body = src[start:end]
    for literal in ('"WARRIOR"', '"ROGUE"', '"MAGE"'):
        assert literal not in body, f"literal {literal!r} in helper — copy must come from i18n"


def test_hero_class_covers_engine_allowed_classes_v1() -> None:
    """The three classes covered here must match the engine's ALLOWED_CLASSES."""
    heroes_py = ROOT / "game" / "alpha" / "heroes.py"
    text = heroes_py.read_text(encoding="utf-8")
    assert "ALLOWED_CLASSES" in text
    for cls in ("warrior", "rogue", "mage"):
        assert f'"{cls}"' in text, f"engine no longer lists {cls!r} in ALLOWED_CLASSES"
