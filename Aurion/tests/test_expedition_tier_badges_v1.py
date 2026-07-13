"""Expedition offer visibility-of-depth guards (2026-07-13 owner-directive slice).

Owner said the expedition list read as sameness — title plus five equal
chips per card. Fix: colour-typed tier badge (TRAINING / ADVENTURE /
PERIL) plus a primary-reward headline (key > best loot > xp), same
grammar as the army role badges.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_EXPED_JS = ROOT / "aurion_web" / "js" / "expedition.js"
_DS_CSS = ROOT / "aurion_web" / "aurion-design-system.css"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def test_expedition_tier_helper_exists_v1() -> None:
    src = _EXPED_JS.read_text(encoding="utf-8")
    assert "function expeditionTierBadge(" in src, "expeditionTierBadge helper missing"


def test_expedition_primary_reward_helper_exists_v1() -> None:
    src = _EXPED_JS.read_text(encoding="utf-8")
    assert "function expeditionPrimaryReward(" in src, "expeditionPrimaryReward helper missing"


def test_expedition_offer_uses_tier_badge_v1() -> None:
    src = _EXPED_JS.read_text(encoding="utf-8")
    assert 'data-testid="expedition-tier-badge"' in src, "tier badge testid must render on the card"


def test_expedition_offer_uses_primary_reward_v1() -> None:
    src = _EXPED_JS.read_text(encoding="utf-8")
    assert 'data-testid="expedition-offer-primary"' in src, "primary reward testid must render on the card"


def test_expedition_tier_i18n_keys_present_en_cs_v1() -> None:
    en = _EN.read_text(encoding="utf-8")
    cs = _CS.read_text(encoding="utf-8")
    for key in (
        "expedition.tierTraining",
        "expedition.tierAdventure",
        "expedition.tierPeril",
        "expedition.primaryKey",
        "expedition.primaryLoot",
        "expedition.primaryXp",
    ):
        assert key in en, f"EN i18n missing {key!r}"
        assert key in cs, f"CS i18n missing {key!r}"


def test_expedition_tier_css_defined_v1() -> None:
    css = _DS_CSS.read_text(encoding="utf-8")
    for cls in (
        ".expedition-tier-badge",
        ".expedition-tier-training",
        ".expedition-tier-adventure",
        ".expedition-tier-peril",
        ".expedition-offer-primary",
    ):
        assert cls in css, f"CSS class {cls} missing — badge would render unstyled"


def test_expedition_tier_helper_uses_i18n_not_literals_v1() -> None:
    """The tier helper must not hard-code 'TRAINING' / 'ADVENTURE' / 'PERIL'."""
    src = _EXPED_JS.read_text(encoding="utf-8")
    start = src.find("function expeditionTierBadge(")
    end = src.find("\nfunction ", start + 1)
    body = src[start:end]
    for literal in ('"TRAINING"', '"ADVENTURE"', '"PERIL"'):
        assert literal not in body, f"literal {literal!r} in helper — copy must come from i18n"
