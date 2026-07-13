"""Hero gear -> battle bridge v1 (D2 close, 2026-07-13 Round 2).

Regular ATTACK previously skipped hero gear because the tick_runner handler
built an `attack_cmd` whose `payload.modifiers` never mentioned a hero-gear
multiplier. dungeon_raid already composed one via `compose_mult_milli`; PvP
raids and NPC-camp attacks did not.

This bridge is the single "read + dispatch" hook — battle_v1 stays untouched.
It loads inventory.json for the attacker, delegates to the existing
`hero_gear_combat_v1.equipped_damage_summary` (same server-truth the UI's
gear panel already surfaces), composes into `modifiers.player_damage_multiplier`
via `hero_gear_combat_v1.compose_mult_milli`, and marks a sentinel
`_hero_gear_applied=True`.

Sentinel is the double-apply guard: if any caller sets it, this bridge
no-ops. dungeon_raid's compose site sets it too, so the ATTACK path can
safely call the bridge even if the same battle later routes through
dungeon logic.

Determinism: pure integer math, one file read (inventory.json). An empty
inventory or an absent player yields mult_milli=1000 (identity) — every
existing golden battle keeps its byte-identical output, no rebaseline.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from game.gear.hero_gear_combat_v1 import compose_mult_milli, dungeon_damage_summary

SENTINEL_KEY = "_hero_gear_applied"


def apply_hero_gear_to_modifiers(
    *,
    workdir: str,
    attacker_id: str,
    modifiers: Dict[str, Any],
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Fold equipped hero gear into `modifiers.player_damage_multiplier`.

    Mutates AND returns `modifiers` so the caller can chain. Idempotent via
    the sentinel key. Fail-closed: on any read error the modifiers dict is
    marked processed (identity mult) so a corrupt inventory does not silently
    keep gear "off" without a signal.
    """
    if not isinstance(modifiers, dict):
        raise TypeError("modifiers must be a dict")
    if modifiers.get(SENTINEL_KEY) is True:
        return modifiers
    aid = str(attacker_id or "").strip()
    if not aid:
        modifiers[SENTINEL_KEY] = True
        return modifiers
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    try:
        summary = dungeon_damage_summary(
            workdir=str(workdir), player_id=aid, repo_root=Path(repo_root)
        )
    except (OSError, ValueError, TypeError, KeyError, AssertionError, ImportError):
        modifiers[SENTINEL_KEY] = True
        return modifiers
    gear_mult_milli = int(summary.get("mult_milli") or 1000)
    if gear_mult_milli != 1000:
        base = modifiers.get("player_damage_multiplier", 1000)
        modifiers["player_damage_multiplier"] = compose_mult_milli(base, gear_mult_milli)
    else:
        modifiers.setdefault("player_damage_multiplier", 1000)
    modifiers[SENTINEL_KEY] = True
    return modifiers
