"""The dungeon room approach (breach / hold / gamble) must be a real player choice.

apply_choice_modifiers in dungeon_raid.py makes breach/hold/gamble genuinely change a
marginal fight (breach +20% dmg/+20% loss, hold -20% loss, gamble +50%/+50%/+30% loot), but
the dungeon modal hardcoded choice:"hold" and never showed the options — the one pre-battle
decision that flips winners was invisible. This guards the surfaced picker + that the raid
command carries the selected choice instead of a hardcoded one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_dungeon_modal_offers_breach_hold_gamble():
    src = _read("js/combat.js")
    for tid in ("dungeon-choice-hold", "dungeon-choice-breach", "dungeon-choice-gamble"):
        assert f'data-testid="{tid}"' in src, f"dungeon modal must render the {tid} option"
    # A choice is tracked and passed into the raid, not hardcoded.
    assert "modal.dataset.dungeonChoice" in src, "the picker must record the selected approach"
    assert "executeDungeonRaidWithTactic(x,y,milSend,archSend,tac,choice)" in src, \
        "confirm must pass the chosen approach into the raid"
    # The raid payload must derive choice from the argument, not a bare literal.
    assert 'const roomChoice=(choice==="breach"||choice==="gamble")?choice:"hold";' in src, \
        "the DUNGEON_RAID payload must use the selected room choice"
    assert 'choice:roomChoice,' in src, "payload.choice must be the selected room choice"


def test_dungeon_choice_labels_exist_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("dungeon.choice.title", "dungeon.choice.hold", "dungeon.choice.holdDesc",
                "dungeon.choice.breach", "dungeon.choice.breachDesc",
                "dungeon.choice.gamble", "dungeon.choice.gambleDesc"):
        assert f'"{key}"' in en, f"{key} missing from en.js (EN SSOT)"
        assert f'"{key}"' in cs, f"{key} missing from cs.js (CS mirror)"
