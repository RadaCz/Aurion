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
    js = _read("js/army.js")
    assert "army.lockedUntilBarracks" in js
    assert "renderArmyLocked" in js


def test_taskmaster_uses_i18n():
    js = _read("js/taskmaster_dock.js")
    village = _read("js/village.js")
    for key in ("taskmaster.kicker", "taskmaster.allQuests", "taskmaster.buildTimeEstimate"):
        assert key in js or key in village
    assert "playerActionStackHtml" in village
