from __future__ import annotations

"""Ruleset registry (Phase 1).

Rulesets define balance/feature knobs for an epoch.
Unknown ruleset_id must hard-fail for determinism and safety.

CEO note:
- Rulesets are the only allowed place to enable/disable PvP and to set
  global safety knobs (newbie shield, cooldowns, market fees).
- Unknown ruleset_id must hard-fail for determinism and safety.
"""

from typing import Any, Dict

RULESETS: Dict[str, Dict[str, Any]] = {
    "base_v1": {
        "name": "Base v1",
        "params": {
            "build_speed_mult": 1.0,
            "train_speed_mult": 1.0,
            "prod_mult": 1.0,
            "pve_loot_mult": 1.0,
            "attack_enabled": True,
            "max_actions_per_tick": 200,
            # PvP / world knobs default to OFF/0 in base.
            "newbie_shield_ticks": 0,
            "attack_cooldown_ticks": 0,
            # Market knobs default.
            "market_fee_bps": 0,
            "market_offer_expiry_ticks": 0,
        },
    },
    "world_v1": {
        "name": "WORLD v1",
        "params": {
            # Keep core multipliers at 1.0 to avoid surprises.
            "build_speed_mult": 1.0,
            "train_speed_mult": 1.0,
            "prod_mult": 1.0,
            "pve_loot_mult": 1.0,
            # PvP is ON, but bounded by newbie shield and cooldowns.
            "attack_enabled": True,
            "newbie_shield_ticks": 60,
            "attack_cooldown_ticks": 3,
            # Market safety: fee + expiry makes the economy non-trivial.
            "market_fee_bps": 50,             # 0.50%
            "market_offer_expiry_ticks": 80,  # offers expire deterministically
            "max_actions_per_tick": 200,
        },
    },
}


def get_ruleset(world: dict) -> dict:
    rs_id = world.get("epoch_ruleset_id", "base_v1")
    if rs_id not in RULESETS:
        # hard fail -> determinism + safety
        raise ValueError(f"Unknown ruleset_id: {rs_id}")
    rs = RULESETS[rs_id]
    params = dict((rs.get("params") or {}))

    patch = world.get("ruleset_patch") if isinstance(world, dict) else None
    if isinstance(patch, dict):
        # merge known keys (SSOT: ruleset_patch overrides base ruleset params)
        taxes = patch.get("taxes") if isinstance(patch.get("taxes"), dict) else {}
        caps = patch.get("caps") if isinstance(patch.get("caps"), dict) else {}
        if taxes:
            # Merge taxes dict (preserve existing keys, override with patch)
            existing_taxes = params.get("taxes", {})
            if not isinstance(existing_taxes, dict):
                existing_taxes = {}
            params["taxes"] = {**existing_taxes, **dict(taxes)}
        if caps:
            # Merge caps dict (preserve existing keys, override with patch)
            existing_caps = params.get("caps", {})
            if not isinstance(existing_caps, dict):
                existing_caps = {}
            params["caps"] = {**existing_caps, **dict(caps)}
        
        # Apply other allowed patch keys to params
        if "upkeep_rate_bonus" in taxes:
            try:
                params["upkeep_rate_bonus"] = int(taxes.get("upkeep_rate_bonus") or 0)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("RULESETS_PARAMS_PARSE_FAILED") from e
        if "max_actions_per_tick" in caps:
            try:
                params["max_actions_per_tick"] = int(caps.get("max_actions_per_tick") or params.get("max_actions_per_tick", 200))
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("RULESETS_PARAMS_PARSE_FAILED") from e

        # WORLD knobs (safe patching: clamps below enforce range)
        if "newbie_shield_ticks" in caps:
            try:
                params["newbie_shield_ticks"] = int(caps.get("newbie_shield_ticks") or params.get("newbie_shield_ticks", 0))
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("RULESETS_PARAMS_PARSE_FAILED") from e
        if "attack_cooldown_ticks" in caps:
            try:
                params["attack_cooldown_ticks"] = int(caps.get("attack_cooldown_ticks") or params.get("attack_cooldown_ticks", 0))
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("RULESETS_PARAMS_PARSE_FAILED") from e
        if "market_fee_bps" in taxes:
            try:
                params["market_fee_bps"] = int(taxes.get("market_fee_bps") or params.get("market_fee_bps", 0))
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("RULESETS_PARAMS_PARSE_FAILED") from e
        if "market_offer_expiry_ticks" in caps:
            try:
                params["market_offer_expiry_ticks"] = int(caps.get("market_offer_expiry_ticks") or params.get("market_offer_expiry_ticks", 0))
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("RULESETS_PARAMS_PARSE_FAILED") from e

    # Safety clamps: rulesets may modify the game, but must not make it unplayable.
    params["max_actions_per_tick"] = max(50, int(params.get("max_actions_per_tick", 200) or 200))
    params["prod_mult"] = max(0.1, float(params.get("prod_mult", 1.0) or 1.0))
    params["pve_loot_mult"] = max(0.1, float(params.get("pve_loot_mult", 1.0) or 1.0))

    # WORLD clamps: keep bounded.
    params["newbie_shield_ticks"] = max(0, min(600, int(params.get("newbie_shield_ticks", 0) or 0)))
    params["attack_cooldown_ticks"] = max(0, min(50, int(params.get("attack_cooldown_ticks", 0) or 0)))
    params["market_fee_bps"] = max(0, min(2000, int(params.get("market_fee_bps", 0) or 0)))
    params["market_offer_expiry_ticks"] = max(0, min(20000, int(params.get("market_offer_expiry_ticks", 0) or 0)))

    return {"name": rs.get("name", rs_id), "params": params}
