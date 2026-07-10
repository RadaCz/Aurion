"""Hero gear slots match the engine (v711 Slice D).

Authority (hero_gear_state_v1 docstring + equip handler): the canonical HERO
gear slots are head / body / weapon — three. The barracks-modal paper doll
rendered SIX (weapon/armor/helm/boots/ring/charm) reading hero.gear.* keys the
canonical store never writes, and mixed squad-role gear into the hero doll.
Reconciled: the doll renders the three canonical slots from the same source
the Armory panel uses (status.inventory.equipped), with the same gear.slot*
names. The six hero.slot* i18n keys are orphans and are gone.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_paper_doll_renders_the_three_canonical_slots():
    army = _read("js/army.js")
    for slot in ("head", "body", "weapon"):
        assert f"hero-slot-{slot}" in army, f"canonical slot {slot} missing from the doll"
    for phantom in ("armor", "helm", "boots", "ring", "charm"):
        assert f"hero-slot-{phantom}" not in army, f"phantom slot {phantom} must be gone"


def test_paper_doll_reads_the_armory_truth():
    army = _read("js/army.js")
    doll = army.split("function heroPaperDollHtml")[1]
    doll = doll[:doll.index("\nfunction ")]
    assert "inventory" in doll and "equipped" in doll, \
        "the doll must read status.inventory.equipped — the same truth the Armory uses"
    assert "gear.slotHead" in doll and "gear.slotBody" in doll and "gear.slotWeapon" in doll, \
        "one name per slot: reuse the Armory's gear.slot* keys"
    assert "gear_by_role" not in doll, "squad-role gear must not leak into the HERO doll"


def test_orphan_hero_slot_keys_are_gone():
    for rel in ("i18n/en.js", "i18n/cs.js", "en.js", "cs.js"):
        src = _read(rel)
        orphans = re.findall(r'"hero\.slot\w+"', src)
        assert not orphans, f"{rel}: orphan hero.slot* keys: {orphans}"
