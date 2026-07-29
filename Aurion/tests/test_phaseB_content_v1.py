"""Phase B content locks (solo-core brief, owner directive 2026-07-28).

The solo run needs more variety so the "one more round" hook has somewhere to go.
Owner target: 3-4 dungeon templates per tier, hero perk paths (tank/damage/utility),
gear synergies. This test locks the AUTHORED CONTRACT of that batch — every
indexed dungeon is walkable, every new perk uses only engine-supported effect
keys, every gear piece obeys the affix contract.

Deterministic: pure config reads. No engine change was made; this is content
into existing systems (per "finish what exists").
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

ROOT = Path(__file__).resolve().parents[1]

# ----- B1 dungeons ------------------------------------------------------------

DUNGEONS = ROOT / "game" / "content" / "dungeons"


def _dungeon_index() -> list[dict]:
    return json.loads((DUNGEONS / "index.json").read_text(encoding="utf-8"))["items"]


def test_b1_at_least_three_templates_per_tier_v1() -> None:
    by_tier: dict[int, list[str]] = {}
    for it in _dungeon_index():
        by_tier.setdefault(int(it["tier"]), []).append(str(it["key"]))
    for tier in (1, 2, 3):
        assert len(by_tier.get(tier, [])) >= 3, (
            f"B1 FAIL: tier {tier} has {len(by_tier.get(tier, []))} templates; owner target ≥3 per tier."
        )


def test_b1_every_indexed_dungeon_is_walkable_v1() -> None:
    for it in _dungeon_index():
        key = str(it["key"])
        p = DUNGEONS / f"dungeon_{key}.json"
        assert p.is_file(), f"{key}: indexed but template file missing"
        tpl = json.loads(p.read_text(encoding="utf-8"))
        steps = tpl.get("steps") or []
        assert steps, f"{key}: no steps"
        for s in steps:
            opts = s.get("options") or []
            assert opts, f"{key}: step {s.get('id')} has no options"
            for o in opts:
                out = o.get("outcome") or {}
                # outcome type must be one of the shapes the alpha walker knows
                # Outcome types the alpha walker understands (audited from the shipped ruins_01/02).
                assert str(out.get("type") or "") in {"loot", "trap", "info", "fight_stub", "reward", "end"}, (
                    f"{key}: step {s.get('id')} option {o.get('id')} has unknown outcome type {out.get('type')!r}"
                )


# ----- B2 hero perks ----------------------------------------------------------

PERKS_P = ROOT / "game" / "content" / "heroes" / "perks_v1.json"

# The engine applies these keys per effect type:
#   * village_modifier_milli / spell_modifier_int / player_modifier_int →
#     production_*, defense_milli, cooldown_delta, scan_radius_bonus
#     (walked by heroes._recompute_modifiers_milli + tick_runner village
#     projection).
#   * hero_combat_modifier_milli → damage/hp/losses/loot_mult_milli
#     (D3 accept-set extension, 2026-07-29 owner brief — folded into
#     battle_v1 via _hero_combat_modifiers).
# Any new perk must use ONLY these keys or we ship dead effects.
SUPPORTED_EFFECT_KEYS = {
    "production_wood_milli", "production_clay_milli",
    "production_iron_milli", "production_food_milli",
    "defense_milli", "cooldown_delta", "scan_radius_bonus",
    # D3 hero combat keys.
    "damage_mult_milli", "hp_mult_milli", "losses_mult_milli", "loot_mult_milli",
}
VALID_PATHS = {"tank", "damage", "utility"}
VALID_CLASSES = {"warrior", "rogue", "mage"}


def _perks() -> dict:
    return json.loads(PERKS_P.read_text(encoding="utf-8"))["perks"]


def test_b2_paths_present_and_diverse_v1() -> None:
    perks = _perks()
    counts: dict[str, int] = {}
    for pid, p in perks.items():
        path = p.get("path")
        assert path in VALID_PATHS, f"{pid}: missing/unknown path {path!r} (need one of {VALID_PATHS})"
        counts[path] = counts.get(path, 0) + 1
    for path in VALID_PATHS:
        assert counts.get(path, 0) >= 2, (
            f"B2 FAIL: only {counts.get(path, 0)} perks in '{path}' path — owner target ≥2 per path."
        )


def test_b2_perk_effect_keys_all_supported_v1() -> None:
    for pid, p in _perks().items():
        for eff in p.get("effects", []):
            k = str(eff.get("key") or "")
            assert k in SUPPORTED_EFFECT_KEYS, (
                f"{pid}: effect key {k!r} not in supported set — engine won't apply it. "
                f"Supported: {sorted(SUPPORTED_EFFECT_KEYS)}"
            )


def test_b2_perk_class_gates_valid_v1() -> None:
    for pid, p in _perks().items():
        gate = p.get("class_gate", [])
        assert gate, f"{pid}: class_gate empty"
        for c in gate:
            assert c in VALID_CLASSES, f"{pid}: unknown class {c!r} in class_gate"


# ----- B3 gear sets -----------------------------------------------------------

GEAR_P = ROOT / "game" / "content" / "gear_v1.json"


def test_b3_gear_catalog_grew_and_stays_valid_v1() -> None:
    doc = json.loads(GEAR_P.read_text(encoding="utf-8"))
    affix_contract = doc.get("affixes") or {}
    assert set(affix_contract.keys()) >= {"damage_boost", "loot_boost", "loss_reduction"}, (
        "B3 FAIL: affix contract changed — the batch is content-only, engine untouched."
    )
    templates = doc.get("gear_templates") or []
    assert len(templates) >= 24, f"B3 FAIL: only {len(templates)} gear pieces (owner target ≥ 24, was 18)"
    valid_slots = set(doc.get("slots", {}).keys())
    valid_rarities = set(doc.get("rarities", {}).keys())
    valid_affixes = set(affix_contract.keys()) | {None}
    for t in templates:
        assert t.get("slot") in valid_slots, f"{t.get('id')}: bad slot {t.get('slot')!r}"
        assert t.get("rarity") in valid_rarities, f"{t.get('id')}: bad rarity {t.get('rarity')!r}"
        assert t.get("affix") in valid_affixes, f"{t.get('id')}: affix {t.get('affix')!r} not in contract"


def test_b3_three_complete_sets_v1() -> None:
    """Each authored set has one piece per slot (head + body + weapon)."""
    doc = json.loads(GEAR_P.read_text(encoding="utf-8"))
    by_set: dict[str, dict[str, str]] = {}
    for t in doc["gear_templates"]:
        s = t.get("set")
        if not s:
            continue
        by_set.setdefault(s, {})[str(t.get("slot"))] = str(t.get("id"))
    assert len(by_set) >= 3, f"B3 FAIL: {len(by_set)} sets authored (target ≥3)"
    for name, pieces in by_set.items():
        for slot in ("head", "body", "weapon"):
            assert slot in pieces, f"set {name!r} missing {slot!r} piece"


def test_b3_set_pieces_share_one_affix_v1() -> None:
    """A set is a coherent kit — all its pieces carry the same affix theme."""
    doc = json.loads(GEAR_P.read_text(encoding="utf-8"))
    by_set: dict[str, list[str]] = {}
    for t in doc["gear_templates"]:
        s = t.get("set")
        if not s:
            continue
        by_set.setdefault(s, []).append(str(t.get("affix") or ""))
    for name, affixes in by_set.items():
        distinct = set(affixes)
        assert len(distinct) == 1, (
            f"set {name!r} pieces disagree on affix ({distinct}) — a discoverable set needs one theme"
        )
