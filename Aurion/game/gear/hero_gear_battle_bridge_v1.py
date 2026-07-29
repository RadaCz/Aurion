"""Hero gear -> battle bridge v1 (D2A close, 2026-07-29): NO-OP.

WHY THIS FILE STILL EXISTS AND IS EMPTY OF LOGIC
------------------------------------------------
Prior to D2A, this bridge was the ONLY code path that folded equipped hero
gear (`hero_gear_combat_v1.equipped_damage_summary`) into a battle's
`modifiers.player_damage_multiplier`. dungeon_raid.py:943 did the same
fold with a sentinel guard so the two authorities didn't double-apply.

D2A reworked hero-gear→combat into a single authority:
  1. `EQUIP_GEAR` (tick_runner) now calls `_recompute_modifiers_milli` on
     the equipping player's hero → writes 4-key deltas into
     `hero.modifiers_milli`.
  2. `battle_v1._hero_combat_modifiers_from_hero` reads that dict and
     folds `{hp/damage/losses/loot}_mult_milli` into the battle math.
  3. Per Q1 (owner ack 2026-07-29): "one damage authority in every
     moment" — this bridge and the dungeon_raid.py:943 compose site are
     removed IN THE SAME SLICE as the recompute wiring, so there's never
     a tick where damage is applied twice.

Function kept as a no-op that still sets the SENTINEL so any existing
caller keeps its idempotence contract; deleting the function outright
would ripple into legacy call sites this slice is not touching.

If a future slice restores a separate damage-fold path here, it MUST
also drop the recompute path's damage_mult_milli contribution — one
authority at a time is a hard invariant, not a style preference.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

SENTINEL_KEY = "_hero_gear_applied"


def apply_hero_gear_to_modifiers(
    *,
    workdir: str,
    attacker_id: str,
    modifiers: Dict[str, Any],
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """No-op: sets the sentinel and returns. Damage now flows via
    `hero.modifiers_milli.damage_mult_milli` → `_hero_combat_modifiers` in
    battle_v1. See file header for the Q1 exactly-once rationale."""
    _ = (workdir, attacker_id, repo_root)  # signatures preserved for callers
    if isinstance(modifiers, dict):
        modifiers[SENTINEL_KEY] = True
    return modifiers
