"""v692 — visible UI strings should use i18n, not hardcoded English in JS modules."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

BANNED_IN_JS = (
    "No offers yet",
    "Post suggested trade",
    "Accept trader offer",
    "Build Barracks to the village first",
)


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_market_strings_use_i18n():
    js = _read("js/market.js")
    assert "market.starterTitle" in js
    assert "market.empty" in js
    assert "No offers yet" not in js


def test_army_locked_uses_i18n():
    # Decision updated 2026-07-09 (owner, DECISIONS.md): militia trains WITHOUT
    # barracks, so the full-screen lock copy (army.lockedUntilBarracks — which
    # claimed the opposite) is retired. The repurposed shared unlock card and
    # the per-unit lock notes must still speak i18n, never literals.
    js = _read("js/army.js")
    for key in ("army.needBarracksVillage", "empty.armyLockedHint", "empty.armyLockedCta",
                "army.unlockScoutHint", "army.unlockArcherHint"):
        assert key in js, f"locked-army copy must come from i18n ({key})"
    assert "renderArmyLocked" in js
    # the retired key must not linger in any catalog — its value states the
    # opposite of the recorded rule (militia trains without barracks)
    for cat in ("i18n/en.js", "i18n/cs.js", "en.js", "cs.js"):
        assert "army.lockedUntilBarracks" not in _read(cat), \
            f"retired untruthful copy must stay deleted ({cat})"


def test_taskmaster_uses_i18n():
    js = _read("js/taskmaster_dock.js")
    village = _read("js/village.js")
    for key in ("taskmaster.kicker", "taskmaster.allQuests", "taskmaster.buildTimeEstimate"):
        assert key in js or key in village
    assert "playerActionStackHtml" in village
