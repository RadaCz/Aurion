"""First-30-min walkthrough finding (owner-approved 2026-07-13): the attack
modal opened by a "Raid" CTA sits over the whole UI and blocks all other
CTAs (map bottom sheet, taskmaster, quest rail, other tabs' primary
actions). If the player hesitates, opens another tab, or clicks the map,
nothing responds until the modal is manually closed -- there is no cancel
CTA visible from every screen, and switchTab doesn't close it.

Fix scope: switchTab must dismiss the combat modal alongside the game
modal it already closes, so navigating away always exits the raid choice
cleanly. This is symmetric to the existing "one modal on top" invariant
openAttackModal itself enforces on OPEN
(test_dungeon_raid_modal_dismiss_v1).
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


def test_switch_tab_dismisses_open_combat_modal():
    src = _read("js/app.js")
    body = _fn_body(src, "function switchTab(")
    assert "closeCombatModal" in body, (
        "switchTab must dismiss the combat modal (attack/dungeon-raid) "
        "so an open raid choice never blocks the rest of the UI when the "
        "player navigates away -- symmetric to the closeGameModal call "
        "already there"
    )


def test_close_combat_modal_is_globally_reachable():
    """switchTab lives in app.js but closeCombatModal is defined in combat.js.
    It must be exported on window (or otherwise reachable) so switchTab can
    guard against combat.js not being loaded yet.
    """
    src = _read("js/combat.js")
    assert "window.closeCombatModal" in src or "typeof closeCombatModal" in _read("js/app.js"), (
        "closeCombatModal must be exposed globally (window.closeCombatModal) "
        "OR switchTab must guard its call with typeof === 'function'; "
        "otherwise a load-order regression silently breaks tab-switch dismiss"
    )
