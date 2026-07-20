"""Hero model for the LIVE dungeon path — the transplant ordered under P10.

Owner decision 2026-07-20: neither dungeon implementation survives whole. The
client routes every entry to `DUNGEON_RAID` (combat.js:1394-1419), so that path
is the shell; `game/alpha/dungeons.py` carries the designed rules, so that is
the brain. The brain moves — the player does not. This module is the transplant
target: ONE place both entry paths (`DUNGEON_ENTER` cap in tick_runner,
`apply_dungeon_raid` in dungeon_raid) read the rules from, so they can never
drift apart again (P3 was exactly that drift).

Transplanted rules (source citations from game/alpha/dungeons.py):
  - hero level from XP: ``1 + xp // 100``            (:778)
  - party power includes a hero term and an additive
    equip bonus — never a separate weak unit          (:384, kills P9 by design)
  - tier >= 2 locked behind hero_level >= 2 OR
    equipment                                          (:516-527)

New (owner's missing sentence, 2026-07-20): the squad cap is COMMAND CAPACITY —
8 is the level-1 value, not a constant. It rises with the hero's level.

Everything is config-driven (`world_config.dungeon`) and the hero-model half is
behind ``hero_model_enabled`` (default False — reversible, goldens untouched).
The base cap itself is NOT behind the flag: "the cap stays 8, a dungeon is a
small elite party" is a standing owner decision, and the live path simply never
enforced it.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

DEFAULT_SQUAD_CAP = 8
DEFAULT_CAP_PER_LEVEL = 1
DEFAULT_DAMAGE_MILLI_PER_LEVEL = 250   # ≈ alpha's +2 power per level on an 8-body party
DEFAULT_XP_PER_ROOM_BASE = 10          # xp = base * tier per CLEARED room
XP_PER_LEVEL = 100                     # alpha/dungeons.py:778


def hero_level_from_xp(xp: Any) -> int:
    """``1 + xp // 100`` — the exact alpha derivation (:778)."""
    try:
        return max(1, 1 + int(xp or 0) // XP_PER_LEVEL)
    except (TypeError, ValueError):
        return 1


def load_hero_level(workdir: str, player_id: str) -> int:
    """Level of this player's hero from the live hero store (alpha/heroes.py)."""
    try:
        from game.alpha.heroes import get_hero
        hero = get_hero(str(workdir), str(player_id))
    except (ImportError, OSError, ValueError, TypeError, KeyError):
        hero = None
    if not isinstance(hero, dict):
        return 1
    return hero_level_from_xp(hero.get("xp"))


def dungeon_cfg(workdir: Optional[str]) -> Dict[str, Any]:
    """The world's dungeon config block, fail-closed to defaults."""
    try:
        from game.mvp.world_config import load_world_config
        cfg = load_world_config(str(workdir)) if workdir else {}
        block = cfg.get("dungeon") if isinstance(cfg, dict) else None
        return block if isinstance(block, dict) else {}
    except (ImportError, OSError, ValueError, TypeError, KeyError):
        return {}


def hero_model_enabled(cfg: Dict[str, Any]) -> bool:
    return bool((cfg or {}).get("hero_model_enabled", False))


def squad_capacity(cfg: Dict[str, Any], hero_level: int) -> int:
    """Command capacity: base cap at L1, +per_level for each level above 1.

    With the hero model off this is exactly the flat base cap.
    """
    try:
        base = int((cfg or {}).get("squad_cap") or DEFAULT_SQUAD_CAP)
    except (TypeError, ValueError):
        base = DEFAULT_SQUAD_CAP
    if not hero_model_enabled(cfg):
        return base
    try:
        per = int((cfg or {}).get("squad_cap_per_level") or DEFAULT_CAP_PER_LEVEL)
    except (TypeError, ValueError):
        per = DEFAULT_CAP_PER_LEVEL
    return base + max(0, int(hero_level) - 1) * per


def hero_damage_mult_milli(cfg: Dict[str, Any], hero_level: int) -> int:
    """Hero's additive damage term as a milli multiplier (1000 = neutral).

    Alpha's pattern is additive power per level (:384); on the multiplier
    channel the live path already uses for hero GEAR, that is
    ``1000 + (level-1) * per_level_milli``. L1 or model-off -> exactly 1000,
    so battle math is byte-identical.
    """
    if not hero_model_enabled(cfg):
        return 1000
    try:
        per = int((cfg or {}).get("hero_damage_milli_per_level") or DEFAULT_DAMAGE_MILLI_PER_LEVEL)
    except (TypeError, ValueError):
        per = DEFAULT_DAMAGE_MILLI_PER_LEVEL
    return 1000 + max(0, int(hero_level) - 1) * per


def tier_locked(cfg: Dict[str, Any], *, tier: int, hero_level: int,
                equip_mult_milli: int) -> bool:
    """Alpha :516-527 — tier >= 2 needs hero_level >= 2 OR equipment."""
    if not hero_model_enabled(cfg):
        return False
    if int(tier) < 2:
        return False
    if int(hero_level) >= 2:
        return False
    if int(equip_mult_milli or 1000) != 1000:
        return False
    return True


def xp_for_cleared_room(cfg: Dict[str, Any], *, tier: int) -> int:
    """Deterministic XP for one CLEARED room; 0 when the model is off."""
    if not hero_model_enabled(cfg):
        return 0
    try:
        base = int((cfg or {}).get("hero_xp_per_room_base") or DEFAULT_XP_PER_ROOM_BASE)
    except (TypeError, ValueError):
        base = DEFAULT_XP_PER_ROOM_BASE
    return max(0, base * max(1, int(tier)))


def credit_hero_xp(workdir: str, player_id: str, amount: int) -> Optional[int]:
    """Add XP to this player's hero in the live store; returns new xp or None.

    Idempotency is the caller's contract: this is called from exactly-once
    command application (the commands ledger dedups by command id), and the
    duplicate-application test pins that.
    """
    if int(amount or 0) <= 0:
        return None
    try:
        from game.alpha.heroes import _load, _save  # same store get_hero reads
    except ImportError:
        return None
    try:
        data = _load(str(workdir))
        hero_id = f"hero_{player_id}"
        for it in data.get("items") or []:
            if isinstance(it, dict) and it.get("hero_id") == hero_id:
                new_xp = max(0, int(it.get("xp") or 0) + int(amount))
                it["xp"] = new_xp
                _save(str(workdir), data)
                return new_xp
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return None
