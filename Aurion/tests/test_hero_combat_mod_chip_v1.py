"""Hero combat-modifier UI chip guards (2026-07-13 D2 close).

Owner directive: "vše s viditelnou UI plochou, nic backend-only." The engine
side of the D2 close (`test_battle_hero_gear_combat_effect_v1.py`) proves
the modifier reaches the battle formula; this file guards the visible
surface: the Army commander card renders one chip per non-zero combat
modifier (damage / hp / losses / loot).
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_ARMY_JS = ROOT / "aurion_web" / "js" / "army.js"
_PLAY_CSS = ROOT / "aurion_web" / "play.css"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"
_STATUS_CLI = ROOT / "game" / "mvp" / "status_cli.py"


def test_hero_combat_mod_helper_exists_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    assert "function heroCombatModChipsHtml(" in src, "heroCombatModChipsHtml helper missing"


def test_hero_combat_mod_helper_wired_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    assert "heroCombatModChipsHtml(hero)" in src, "helper must be called from commander card render"


def test_hero_combat_mod_i18n_keys_present_en_cs_v1() -> None:
    en = _EN.read_text(encoding="utf-8")
    cs = _CS.read_text(encoding="utf-8")
    for key in (
        "army.gearMod.damage",
        "army.gearMod.hp",
        "army.gearMod.losses",
        "army.gearMod.loot",
    ):
        assert key in en, f"EN i18n missing {key!r}"
        assert key in cs, f"CS i18n missing {key!r}"


def test_hero_combat_mod_css_defined_v1() -> None:
    css = _PLAY_CSS.read_text(encoding="utf-8")
    assert ".hero-gear-mod-chip" in css, "CSS class .hero-gear-mod-chip missing"


def test_status_ships_hero_combat_modifiers_v1() -> None:
    """Server surfaces the combat modifiers so the client mirror is not a lie."""
    src = _STATUS_CLI.read_text(encoding="utf-8")
    assert '"combat_modifiers"' in src, "status hero_summary must ship combat_modifiers"
    for key in ("hp_mult_milli", "damage_mult_milli", "losses_mult_milli", "loot_mult_milli"):
        assert key in src, f"combat_modifiers must expose {key!r}"


def test_hero_combat_mod_helper_uses_i18n_not_literals_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    start = src.find("function heroCombatModChipsHtml(")
    end = src.find("\nfunction ", start + 1)
    body = src[start:end]
    for literal in ('"Damage"', "'Damage'", '"HP "', '"Losses"', '"Loot"'):
        assert literal not in body, f"literal {literal!r} in helper — copy must come from i18n"
