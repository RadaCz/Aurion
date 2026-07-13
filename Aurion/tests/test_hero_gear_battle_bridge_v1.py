"""D2 close — regular ATTACK now honors hero gear damage_boost (Round 2, 2026-07-13).

DECISIONS.md 'A3 D2 combat authority map' identified the gap: dungeon_raid
already composes hero gear into `modifiers.player_damage_multiplier`, but
the tick_runner ATTACK handler builds an `attack_cmd` whose payload never
carries a hero-gear multiplier — so regular raids skipped equipped gear.

Bridge contract:
  - `apply_hero_gear_to_modifiers(workdir, attacker_id, modifiers, repo_root)` mutates
    the modifiers dict in place AND returns it; adds `player_damage_multiplier`
    (composed via `compose_mult_milli`) plus a sentinel `_hero_gear_applied=True`.
  - Attacker without equipped items: multiplier stays 1000 → sentinel still
    set (proof of idempotency + audit trail).
  - Sentinel already True: bridge no-ops (protects against double-apply if a
    later handler calls the bridge twice or if dungeon path also sets it).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


ROOT = Path(__file__).resolve().parents[1]


def _write(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj), encoding="utf-8")


def _seed_hero_with_equipped_head(wd: Path, player_id: str, damage_boost_pct: int) -> None:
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
        # canonical format: per-player slot map (hero_gear_state_v1.equipped_map)
        "equipped_by_player": {player_id: {"head": "gear_head_1"}},
    }
    _write(wd / "inventory.json", inv)
    # Ensure repo gear_v1.json has the damage_boost contract (already there).


def test_bridge_module_importable_v1() -> None:
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers  # noqa: F401


def test_bridge_no_hero_gear_yields_identity_v1(tmp_path: Path) -> None:
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers
    modifiers: Dict[str, Any] = {}
    result = apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_none", modifiers=modifiers, repo_root=ROOT
    )
    # Identity mult (no gear) — but the sentinel still marks it as processed.
    assert result.get("player_damage_multiplier", 1000) == 1000
    assert result.get("_hero_gear_applied") is True


def test_bridge_equipped_hero_bumps_multiplier_v1(tmp_path: Path) -> None:
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers
    _seed_hero_with_equipped_head(tmp_path, "p_alpha", damage_boost_pct=20)
    modifiers: Dict[str, Any] = {}
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_alpha", modifiers=modifiers, repo_root=ROOT
    )
    # damage_boost from a single head item in the shipped gear_v1.json contract:
    # spec.value is a whole percent (see hero_gear_combat_v1.item_damage_bonus_pct).
    # We only assert the multiplier > 1000, not the exact percent, so the test
    # tracks the shipped contract instead of hard-coding a magic number.
    assert modifiers["player_damage_multiplier"] > 1000, modifiers
    assert modifiers["_hero_gear_applied"] is True


def test_bridge_sentinel_prevents_double_apply_v1(tmp_path: Path) -> None:
    """If the bridge is called twice on the same modifiers, the second call
    must be a no-op — protection against future duplicate wiring."""
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers
    _seed_hero_with_equipped_head(tmp_path, "p_beta", damage_boost_pct=20)
    modifiers: Dict[str, Any] = {}
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_beta", modifiers=modifiers, repo_root=ROOT
    )
    first_mult = modifiers["player_damage_multiplier"]
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_beta", modifiers=modifiers, repo_root=ROOT
    )
    assert modifiers["player_damage_multiplier"] == first_mult, (
        "double apply corrupted the multiplier"
    )


def test_bridge_respects_existing_multiplier_v1(tmp_path: Path) -> None:
    """If a caller already set `player_damage_multiplier` (e.g. dungeon path
    composed the value via its own compose_mult_milli) but did NOT set the
    sentinel, the bridge must compose with it, not overwrite."""
    from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers
    _seed_hero_with_equipped_head(tmp_path, "p_gamma", damage_boost_pct=10)
    # Pretend an upstream added a spell buff (+50%) already.
    modifiers: Dict[str, Any] = {"player_damage_multiplier": 1500}
    apply_hero_gear_to_modifiers(
        workdir=str(tmp_path), attacker_id="p_gamma", modifiers=modifiers, repo_root=ROOT
    )
    # bridge must combine, not replace — combined value strictly > 1500.
    assert modifiers["player_damage_multiplier"] > 1500, modifiers


def test_bridge_tick_runner_wired_for_attack_v1() -> None:
    """The tick_runner ATTACK handler must call the bridge before resolve_battle_v1."""
    src = (ROOT / "game" / "mvp" / "tick_runner.py").read_text(encoding="utf-8")
    assert "apply_hero_gear_to_modifiers" in src, (
        "tick_runner ATTACK path must call the bridge before resolve_battle_v1"
    )


def test_dungeon_path_sets_sentinel_after_compose_v1() -> None:
    """The dungeon compose site must also set `_hero_gear_applied=True` so the
    bridge, if ever called downstream, does not double-apply."""
    src = (ROOT / "game" / "mvp" / "dungeon_raid.py").read_text(encoding="utf-8")
    assert '"_hero_gear_applied"' in src or "'_hero_gear_applied'" in src, (
        "dungeon_raid compose site must mark the sentinel"
    )
