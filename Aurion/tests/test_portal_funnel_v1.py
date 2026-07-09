"""Portal Phase 8.3 — guest golden-loop funnel static contracts."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_PLAY = ROOT / "aurion_web" / "play.html"
_FUNNEL = ROOT / "aurion_web" / "js" / "onboard_funnel.js"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CSS = ROOT / "aurion_web" / "play.css"
_COACH = ROOT / "aurion_web" / "js" / "coach.js"
_ARMY = ROOT / "aurion_web" / "js" / "army.js"
_RAILS = ROOT / "aurion_web" / "js" / "shell_rails.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_play_html_onboard_funnel_script_v1() -> None:
    html = _read(_PLAY)
    assert "onboard_funnel.js" in html


def test_onboard_funnel_session_storage_and_steps_v1() -> None:
    js = _read(_FUNNEL)
    assert "aurion.onboard.funnel.step" in js
    assert "sessionStorage" in js
    assert "onboard-funnel-step-1" in js
    assert "onboard-funnel-step-2" in js
    assert "onboard-funnel-map-cta" in js
    assert "onboard-funnel-dismiss" in js
    assert "attention-primary-cta" in js
    assert "build_train" in js and "map" in js


def test_onboard_funnel_i18n_v1() -> None:
    js = _read(_FUNNEL)
    en = _read(_EN)
    for key in ("onboard.funnel.step1", "onboard.funnel.step2", "onboard.funnel.dismiss"):
        assert key in js
        assert key in en


def test_onboard_funnel_highlight_css_v1() -> None:
    css = _read(_CSS)
    assert ".onboard-funnel-highlight" in css


def test_faction_economy_tooltip_wired_v1() -> None:
    coach = _read(_COACH)
    en = _read(_EN)
    assert "factionEconomyHint" in coach
    assert "faction.ferrogoth.economy" in en
    assert 'dataset.testid="faction-badge"' in coach


_RAILS = ROOT / "aurion_web" / "js" / "shell_rails.js"


def test_army_gear_chips_and_hero_magic_v1() -> None:
    army = _read(_ARMY)
    en = _read(_EN)
    assert 'dataset.testid="army-salvage-chip"' in army
    assert 'dataset.testid="army-craft-chip"' in army
    assert "openGearFlowAction" in army
    assert 'data-testid="hero-spell-count"' in army or 'dataset.testid="hero-spell-count"' in army
    # UI audit P0 (2026-07-09): no "Magic: deferred" chip for players until magic gameplay exists.
    assert "hero-magic-deferred" not in army
    assert "army.magicDeferred" not in army
    assert 'data-testid="hero-spell-list"' in army or 'dataset.testid="hero-spell-list"' in army
    assert "heroSpellListHtml" in army
    assert "army.spellCount" in en
    assert "army.magicDeferred" not in en
    assert "army.spellbookTitle" in en


def test_mafia_attention_rail_wired_v1() -> None:
    rails = _read(_RAILS)
    en = _read(_EN)
    assert "mafiaSurface" in rails
    assert 'data-testid="mafia-rail-item"' in rails or 'dataset.testid="mafia-rail-item"' in rails
    assert "rails.mafia" in en
    assert "mafia.op.extort" in en
