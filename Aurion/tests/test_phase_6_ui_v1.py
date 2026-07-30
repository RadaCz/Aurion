"""LOCK (Phase 6 UI, 2026-07-30) — decision-driving UI is wired
end-to-end. The pieces the player must see before every fight
(incoming threat clock, tactic picker, enemy read, hero spell)
have live client hooks.

Owner brief 2026-07-30 (root-first combat rebuild, Phase 6):
    Hlavní obrazovky přestav kolem rozhodnutí: incoming-threat
    hodiny na očích, pre-fight volba (composice/taktika/hrdina)
    jako čistá obrazovka, čitelný read nepřítele, viditelná bojová
    identita hrdiny. Kanonické UI (play.html + aurion_web/js),
    žádné inline onclick, i18n en+cs.

Pre-Phase-6 pieces (already live from earlier phases):
  Phase 1: active-orders-threat row with live ETA countdown
           (aurion_web/js/active_orders.js).
  Phase 2: tactic-picker with 4 default-visible cards
           (aurion_web/js/combat.js TACTIC_DEFAULT_VISIBLE).
  Phase 4: /api/game/quick/raid forwards battle_loadout from body
           (clients/game_api/quick_actions_route.py).

Phase 6 adds the client-side wire that FEEDS the Phase 4 route:
  - combat.js.autoPickHeroSpell() reads hero inventory and picks
    SIPHON_FOOD or BANNER_RESOLVE_MAJOR when the required item is
    owned. executeRaidWithTactic ships spell_id in the body.
  - Server gate stays authoritative (Phase 4 lock); the client
    can't fake ownership.

Invariants pinned:
  1. combat.js contains autoPickHeroSpell wire that reads inventory.
  2. Raid POST body includes spell_id when the picker returns one.
  3. TACTIC_DEFAULT_VISIBLE still exposes 4 tactics (Phase 2
     regression floor).
  4. Threat-clock rail row present in active_orders.js.
  5. No inline onclick in the new spell wire (canonical-UI hygiene).

This is a source-inspection lock — the actual client behavior is
verified in live boundary checks; this test guards against future
edits silently stripping the wires.
"""

from __future__ import annotations

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
COMBAT_JS = ROOT / "aurion_web" / "js" / "combat.js"
ACTIVE_ORDERS_JS = ROOT / "aurion_web" / "js" / "active_orders.js"
QUICK_ROUTE = ROOT / "clients" / "game_api" / "quick_actions_route.py"


@pytest.fixture(scope="module")
def combat_src() -> str:
    return COMBAT_JS.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def active_orders_src() -> str:
    return ACTIVE_ORDERS_JS.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def route_src() -> str:
    return QUICK_ROUTE.read_text(encoding="utf-8")


def test_auto_pick_hero_spell_wire_present_v1(combat_src) -> None:
    """combat.js must contain the autoPickHeroSpell function that reads
    inventory and returns a spell id."""
    assert "function autoPickHeroSpell" in combat_src, (
        "PHASE 6 UI FAIL: combat.js no longer defines autoPickHeroSpell. "
        "Without it, the client never sends spell_id and hero spells stay "
        "dark in field raids even though the Phase 4 backend wire is ready."
    )
    for needle in ("scroll_siphon", "SIPHON_FOOD",
                   "staff_resolve", "BANNER_RESOLVE_MAJOR"):
        assert needle in combat_src, (
            f"PHASE 6 UI FAIL: combat.js missing '{needle}' — spell auto-"
            f"pick logic incomplete."
        )


def test_raid_body_includes_spell_id_v1(combat_src) -> None:
    """executeRaidWithTactic must include spell_id in the raid POST
    body when the auto-picker returns one. Regression guard against a
    future refactor that drops the wire."""
    assert "body.spell_id" in combat_src, (
        "PHASE 6 UI FAIL: executeRaidWithTactic no longer writes spell_id "
        "into the raid body. Hero spells drop back to dungeon-only despite "
        "the backend forward being in place."
    )
    assert "autoPickHeroSpell()" in combat_src, (
        "PHASE 6 UI FAIL: executeRaidWithTactic no longer calls "
        "autoPickHeroSpell()."
    )


def test_tactic_picker_defaults_to_four_v1(combat_src) -> None:
    """Phase 2 opened the tactic picker to 4 default-visible cards.
    Guard against a silent revert to 2."""
    assert 'TACTIC_DEFAULT_VISIBLE' in combat_src, (
        "PHASE 6/2 UI FAIL: TACTIC_DEFAULT_VISIBLE missing."
    )
    # Four expected identifiers must all appear in the default list literal.
    for tid in ("AGGRESSIVE_PUSH", "STEADY_ADVANCE", "FEINT_PROBE", "AMBUSH_SCREEN"):
        assert f'"{tid}"' in combat_src, (
            f"PHASE 6/2 UI FAIL: {tid} no longer in TACTIC_DEFAULT_VISIBLE. "
            f"Player sees fewer decision options — Phase 2 regression."
        )


def test_active_orders_shows_incoming_threat_v1(active_orders_src) -> None:
    """The Phase 1 threat clock row on the active-orders rail must
    stay present — that's the visible ETA countdown the brief made
    non-negotiable."""
    assert 'threat.incomingAttack' in active_orders_src, (
        "PHASE 6/1 UI FAIL: active_orders.js dropped the incoming-threat "
        "row. The 14-tick countdown before an NPC retaliation lands "
        "becomes invisible."
    )
    assert 'active-orders-threat' in active_orders_src, (
        "PHASE 6/1 UI FAIL: active-orders-threat testid missing."
    )


def test_no_inline_onclick_in_spell_wire_v1(combat_src) -> None:
    """Canonical-UI hygiene: the new spell wire must not use inline
    onclick strings in innerHTML. play.html enforces this via a
    forbidden-pattern guard elsewhere; this is a targeted check for
    the code I added."""
    # Extract the autoPickHeroSpell region + executeRaidWithTactic
    # and assert no `onclick=` inline within them.
    start = combat_src.find("function autoPickHeroSpell")
    if start == -1:
        pytest.skip("autoPickHeroSpell not present; covered by earlier test")
    end = combat_src.find("async function doSetDefaultDefenseTactic", start)
    region = combat_src[start:end] if end > start else combat_src[start:]
    assert 'onclick="' not in region and "onclick='" not in region, (
        "PHASE 6 HYGIENE FAIL: new spell wire uses inline onclick — "
        "violates canonical-UI XSS guard."
    )
