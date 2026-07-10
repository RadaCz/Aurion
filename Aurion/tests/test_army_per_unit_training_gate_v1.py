"""Per-unit training gate (owner decision 2026-07-09, STATE RESOLVED).

The engine (tick_runner KROK 46) never required barracks for MILITIA — only
archer/scout gate on it. The UI blanket-locked the whole army screen behind
barracks, lying stricter than the game. New contract, matching the engine:

  militia — always trainable (barracks 0 included)
  scout   — barracks >= 1 (scoutUnlocked, the same gate the backend enforces)
  archer  — barracks >= 2 or archery research (archerUnlocked)

Locked units stay VISIBLE with an inline per-unit reason, and one shared
unlock card (renderArmyLocked, repurposed from the old full-screen lock)
carries the single build-barracks CTA. Static contracts; the live proof is
the extended first-15min browser gate (militia button enabled pre-barracks).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"
ARMY = (WEB / "js" / "army.js").read_text(encoding="utf-8")


def test_no_blanket_barracks_gate():
    assert "canTrain=barracksLv>0" not in ARMY.replace(" ", ""), \
        "training must gate per unit, not on a blanket barracks check"
    # the hard full-screen lock at barracks 0 is gone
    flat = ARMY.replace(" ", "").replace("\n", "")
    assert "if(barracksLv<=0){renderArmyLocked();return;}" not in flat


def test_units_roster_shows_all_three_with_per_unit_gates():
    # Scope: the ARMY SCENE roster (renderArmy). The barracks-building modal
    # keeps its contextual list — it only opens from a built barracks, where
    # the scout gate is already satisfied.
    scene = ARMY.split("function renderArmy(")[1]
    flat = scene.replace(" ", "")
    # scout/archer are no longer hidden — they render locked with a reason
    assert "if(archerUnlocked())units.push" not in flat
    assert "if(scoutUnlocked())units.push" not in flat
    assert "trainable:archerUnlocked()" in flat
    assert "trainable:scoutUnlocked()" in flat


def test_locked_units_carry_inline_reason():
    assert '"army-lock-note-"' in ARMY, "locked unit needs an inline reason (dataset testid)"
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    for key in ("army.unlockScoutHint", "army.unlockArcherHint"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_shared_unlock_card_repurposed_not_deleted():
    # renderArmyLocked survives as the ONE shared unlock card under the roster
    # (guards elsewhere assert the symbol; the old decision's full-screen lock
    # is retired per the owner's 2026-07-09 resolution).
    assert "function renderArmyLocked" in ARMY
    assert "appendChild(renderArmyLocked())" in ARMY.replace(" ", "")
    assert 'dataset.testid="army-locked-empty"' in ARMY
    assert "army-locked-cta" in ARMY


def test_train_buttons_keep_per_unit_disabled_literal():
    # first-screen guard relies on this exact literal; it now reads per-unit.
    assert "b.disabled=!canTrain" in ARMY.replace(" ", "")
