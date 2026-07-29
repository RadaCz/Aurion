"""D2A (2026-07-29 owner Q1) — bridge is now a NO-OP.

The prior D2-close bridge composed equipped-hero damage into
`modifiers.player_damage_multiplier`. Post-D2A the damage path flows via
`hero.modifiers_milli.damage_mult_milli` → `_hero_combat_modifiers` in
battle_v1 (one authority, exactly-once). The bridge kept its signature so
existing callers don't ripple, but the fold body is empty.

This file pins the new contract:
  1. Function is importable and callable with the original signature.
  2. It never adds a `player_damage_multiplier` key on its own.
  3. It never mutates an existing `player_damage_multiplier`.
  4. It always sets the `_hero_gear_applied` sentinel (idempotency contract
     kept so any downstream double-caller still no-ops).
  5. dungeon_raid.py's compose site also stops writing damage — its
     `_hero_gear_applied` marker stays for the same idempotence reason.
  6. tick_runner.py's ATTACK path still calls the bridge (its call is now
     a cheap sentinel-set; leaving the site intact means any future re-
     enable of the fold lands in one place).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict


ROOT = Path(__file__).resolve().parents[1]


def _write(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj), encoding="utf-8")


def _seed_hero_with_equipped_head(wd: Path, player_id: str, damage_boost_pct: int) -> None:
    """Kept for parity with the pre-D2A fixture shape so any future re-enable
    of the bridge can reuse the same seed. damage_boost_pct is retained as a
    knob but not asserted on (the bridge is no-op post-D2A)."""
    _ = damage_boost_pct
    inv = {
        "schema": "inventory_v0",
        "items": [
            {
                "item_id": "gear_head_1",
                "type": "equipment",
                "owner_id": player_id,
                "slot": "head",
                "key": "helmet_common",
                "affix": "damage_boost",
                "rarity": "common",
                "source": {"kind": "dungeon_clear"},
            }
        ],
        "equipped_by_player": {player_id: {"head": "gear_head_1"}},
    }
    _write(wd / "inventory.json", inv)


def test_bridge_module_importable_v1() -> None:
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers  # noqa: F401


def test_bridge_is_no_op_on_empty_modifiers_v1(tmp_path: Path) -> None:
    """Empty modifiers in → sentinel set, no `player_damage_multiplier`
    key added by the bridge."""
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers
    modifiers: Dict[str, Any] = {}
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_none", modifiers=modifiers, repo_root=ROOT,
    )
    assert modifiers.get("_hero_gear_applied") is True, modifiers
    assert "player_damage_multiplier" not in modifiers, (
        "D2A REGRESSION: bridge added player_damage_multiplier — Q1 mandates "
        "damage flows via hero.modifiers_milli.damage_mult_milli, not through "
        "the bridge. Re-check that hero_gear_battle_bridge_v1 is still a no-op."
    )


def test_bridge_leaves_existing_multiplier_untouched_v1(tmp_path: Path) -> None:
    """If a caller already set player_damage_multiplier (spell buff, dungeon
    choice), the bridge must NOT touch it — otherwise D2A's exactly-once
    damage invariant is silently broken."""
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers
    _seed_hero_with_equipped_head(tmp_path, "p_gamma", damage_boost_pct=10)
    modifiers: Dict[str, Any] = {"player_damage_multiplier": 1500}
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_gamma", modifiers=modifiers, repo_root=ROOT,
    )
    assert modifiers["player_damage_multiplier"] == 1500, (
        f"D2A INVARIANT VIOLATED: bridge changed player_damage_multiplier from "
        f"1500 to {modifiers['player_damage_multiplier']}. Bridge must stay a "
        f"no-op; damage flows via modifiers_milli."
    )
    assert modifiers.get("_hero_gear_applied") is True


def test_bridge_idempotent_across_multiple_calls_v1(tmp_path: Path) -> None:
    """Double-apply protection stays even though the fold is gone — a future
    re-enable would need the sentinel to still gate on second entry."""
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers
    _seed_hero_with_equipped_head(tmp_path, "p_beta", damage_boost_pct=20)
    modifiers: Dict[str, Any] = {"player_damage_multiplier": 1200}
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_beta", modifiers=modifiers, repo_root=ROOT,
    )
    first_mult = modifiers["player_damage_multiplier"]
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_beta", modifiers=modifiers, repo_root=ROOT,
    )
    assert modifiers["player_damage_multiplier"] == first_mult == 1200


def test_bridge_source_never_composes_damage_v1() -> None:
    """Source-shape guard so a future edit that reintroduces the damage fold
    trips here before shipping. The bridge file must not import
    `compose_mult_milli` or `dungeon_damage_summary` — both are the D2-close
    compose hooks. Deleting the imports is the surest way to keep the fold
    gone."""
    src = (ROOT / "game" / "gear" / "hero_gear_battle_bridge_v1.py").read_text(encoding="utf-8")
    for banned in ("compose_mult_milli", "dungeon_damage_summary"):
        assert banned not in src, (
            f"D2A REGRESSION: bridge source imported/used {banned}. Q1 "
            "mandates the fold stays gone — damage flows via modifiers_milli, "
            "not the bridge. If re-enabling this fold is intended, first drop "
            "the modifiers_milli damage contribution IN THE SAME SLICE."
        )


def test_dungeon_path_no_longer_composes_damage_v1() -> None:
    """dungeon_raid.py's KROK 116 site used to fold hero damage into
    player_damage_multiplier via compose_mult_milli. D2A removed that fold
    (owner Q1 same-slice bridge deprecation). The sentinel + P10 hero-level
    mult still stand; the gear damage fold specifically must be gone."""
    src = (ROOT / "game" / "mvp" / "dungeon_raid.py").read_text(encoding="utf-8")
    # Sentinel + P10 hero-level compose_mult_milli both stay. What must NOT
    # be here is a `dungeon_damage_summary`-derived compose site that writes
    # `player_damage_multiplier` for gear.
    # Concrete regression shape: the pre-D2A code did
    #   if int(gear_bonus.get("mult_milli") or 1000) != 1000:
    #       modifiers["player_damage_multiplier"] = compose_mult_milli(
    #           modifiers.get("player_damage_multiplier", 1000),
    #           int(gear_bonus.get("mult_milli") or 1000),
    #       )
    # The 'gear_bonus.get("mult_milli")' fold pattern is the exact shape.
    assert not re.search(
        r'gear_bonus\.get\("mult_milli"\)[^\n]+\!=\s*1000',
        src,
    ), (
        "D2A REGRESSION: dungeon_raid.py contains the D2-close gear damage "
        "fold (compose from gear_bonus.mult_milli into player_damage_multi"
        "plier). Q1 mandates this fold stays gone."
    )


def test_bridge_tick_runner_wired_for_attack_v1() -> None:
    """ATTACK path still calls the bridge (the call is now a cheap sentinel-
    set). Keeping the call site means any future re-enable lands in one
    place; deleting it would ripple through every attack handler when the
    fold comes back."""
    src = (ROOT / "game" / "mvp" / "tick_runner.py").read_text(encoding="utf-8")
    assert "apply_hero_gear_to_modifiers" in src, (
        "tick_runner ATTACK path lost its bridge call — a future D2 re-enable "
        "would need to re-add this wire."
    )


def test_dungeon_path_sets_sentinel_after_compose_v1() -> None:
    """Sentinel stays for double-apply protection even though the fold is
    gone. If any downstream caller ever fires the bridge on the same
    modifiers dict, the sentinel stops it from re-processing."""
    src = (ROOT / "game" / "mvp" / "dungeon_raid.py").read_text(encoding="utf-8")
    assert '"_hero_gear_applied"' in src or "'_hero_gear_applied'" in src, (
        "dungeon_raid compose site must still mark the sentinel."
    )
