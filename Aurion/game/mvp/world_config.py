from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


DEFAULTS: Dict[str, Any] = {
    "schema": "world_config_v1",
    # Configuration profile name.
    # If set to a known profile, config is merged as:
    #   DEFAULTS <- profile <- workdir overrides
    # Profiles live in repo: game/config/world_profiles/<profile>.json
    "profile": "custom",
    "economy_governor_enabled": False,
    "require_tx_id_for_econ": False,
    "metrics": {"day_len": 1000, "week_len": 7000},
    "progression_guard": {
        "enabled": False,
        "write_snapshot": False,
        "daily": {
            "npc_wins": {"soft": 20, "hard": 40},
            "dd_expeditions_completed": {"soft": 5, "hard": 10},
            "keys_minted": {"soft": 3, "hard": 6},
            "market_accepts": {"soft": 10, "hard": 20},
        },
        "weekly": {
            "wars_participated": {"soft": 5, "hard": 10},
            "dungeon_runs": {"soft": 10, "hard": 20},
            "keys_spent": {"soft": 5, "hard": 10},
        },
    },
    "economy": {
        "report_every_ticks": 0
    },
    "pvp": {
        "enabled": False,
        "whitelist": [],
        "protection_ticks": 5000,
        "target_cooldown_ticks": 200,
        "daily_pair_limit": 10,
    },
    "daily": {
        "reward": {"wood": 40, "clay": 40},
        "score_bonus": 25,
        "kinds": ["npc_tier1", "create_offer", "accept_offer"],
        "v2_enabled": False,
    },
    "weekly_rewards": {
        "v1_enabled": False,
        "title": "Weekly Chest",
        "description": "Earn points all week (raids, dungeons, trades, votes) and claim a chest.",
        "points_target": 10,
        "points_weights": {"raid_wins": 1, "dungeon_clears": 3, "trades": 1, "votes": 2},
        "reward": {"wood": 160, "clay": 160, "iron": 80, "food": 80},
        "score_bonus": 100
    },
    "market": {
        "lock_ttl_ticks": 30,
        "max_offers_per_player": 10,
        "offer_ttl_ticks": 200,
        "listing_fee": {},
        "accept_fee": {},
        "trade_travel_base_ticks": 0,
        "trade_travel_ticks_per_tile": 0,
        "fail_closed_journal": False,
    },
    "item_market": {
        "offer_ttl_ticks": 200,
        "fail_closed_journal": True,
        # Settlement currency for item market (internal accounting; not tokenized).
        "settlement_currency": "premium",
        # Premium settlement fee (basis points). 0 disables fee.
        "premium_fee_bp": 0,
        "premium_fee_min": 0,
        # Tradeable items are constrained by prefixes (fail-closed).
        "tradeable_prefixes": ["book/", "key/", "bp/", "equip/", "cosmetic/", "voucher/"],
        "non_tradeable_prefixes": ["research/", "system/", "admin/"],
        "max_trades_per_pair_per_day": 0,
    },
    "hero_market": {
        # Hero gear market (GOLD-based). Fee is applied on BUY as basis points.
        # - fee_bp: 0..10000 (e.g. 500 = 5.00%)
        # - fee_min: absolute minimum fee in GOLD (0 disables)
        # - fee_sink_account: wallet account to receive fees
        "fee_bp": 0,
        "fee_min": 0,
        "fee_sink_account": "sink",
    },
    "intel": {
        # When enabled, alliance members share seen/scanned tiles (server-side).
        # This only affects visibility filtering in API responses; it does not mutate TRUTH.
        "share_alliance_scans": False,
        # Role-based intel sharing:
        # - share_requires_roles: only scans/seen from members with these roles are shared.
        # - share_visible_to_roles: only recipients with these roles receive shared intel.
        # Both lists are compared case-sensitively against alliances.json alliance.roles values.
        "share_requires_roles": ["leader", "officer", "scout"],
        "share_visible_to_roles": ["leader", "officer", "member", "scout"],
        # Scan journal is stored per player in players.json; this is a soft cap (drop oldest).
        "max_scan_journal": 200,
        "scan_objective_mode": "new_tiles",  # 'new_tiles'|'scan_actions'
    },
    "alliance": {
        "require_invite": False,
        "invite_roles": ["leader", "officer"],
        "treasury_spend_roles": ["leader", "officer"],
        "treasury_spend_caps": {"per_day": 0, "per_season": 0},
        # Invite lifecycle in ticks (deterministic).
        "invite_ttl_ticks": 600,
        "max_pending_invites": 50,
    },
    "npc": {
        "tiers": {
            "1": {
                "refill_resources": {"wood": 200, "clay": 200, "iron": 120, "food": 120},
                "refill_troops": {"militia": 3, "archer": 0},
                "cooldown_win": 180,
                "cooldown_loss": 90,
                "difficulty": "Easy",
            },
            "2": {
                "refill_resources": {"wood": 350, "clay": 350, "iron": 220, "food": 220},
                "refill_troops": {"militia": 6, "archer": 2},
                "cooldown_win": 240,
                "cooldown_loss": 120,
                "difficulty": "Normal",
            },
            "3": {
                "refill_resources": {"wood": 550, "clay": 550, "iron": 350, "food": 350},
                "refill_troops": {"militia": 9, "archer": 5},
                "cooldown_win": 300,
                "cooldown_loss": 150,
                "difficulty": "Hard",
            },
        }
    },
    # Owner decision 2026-07-20 (P9 resolution): battle stats resolve in milli —
    # the fixed-point currency the engine already uses for loot multipliers and
    # basis points. ON by default (deliberate, goldens regenerated with it);
    # the flag exists as a reversibility valve, not as a soft launch.
    "combat": {
        "milli_stats_enabled": True,
    },
    "dungeon": {
        "entry_fee": {},
        "run_enabled": False,  # Gate for dungeon run execution (default off for baseline stability)
        # Owner decision 2026-07-20: a dungeon is a small elite party, not a mass raid.
        # The number was a bare literal in tick_runner ("P50.5"); it lives here so a world
        # profile can tune it. Counted across EVERY unit in the squad, not just militia
        # and archer — role units are real (a cleared room returns spear_t1 survivors).
        "squad_cap": 8,
        # P10 transplant (owner decision 2026-07-20): the designed hero model from
        # game/alpha/dungeons.py moves into the LIVE DUNGEON_RAID path, behind this
        # flag (default off = byte-identical behavior, goldens untouched).
        # squad_cap is the LEVEL-1 command capacity, not a constant: capacity rises
        # by squad_cap_per_level per hero level. Hero damage rides the same milli
        # multiplier channel as hero gear. Tier >= 2 locks behind hero_level >= 2
        # OR equipment (alpha :516-527). XP per cleared room = base * tier.
        "hero_model_enabled": False,
        "squad_cap_per_level": 1,
        "hero_damage_milli_per_level": 250,
        "hero_xp_per_room_base": 100,  # calibrated 2026-07-20: within-run L1->L2->L3 carries the boss
    },
    "wallet": {
        # Wallet ledger invariants (premium economy).
        # sink_accounts: balances in these accounts are excluded from supply and cannot be debited.
        "sink_accounts": ["sink"],
        # When False, any wallet debit that would make a balance negative is rejected.
        "allow_negative": False,
    },
    "pve": {
        # WORLD knobs for PvE loops.
        "require_dungeon_key": False,
        "hero_lock_enabled": False,
        "dungeon_rewards_use_items": False,
        # Deterministic key rarity (per 10_000). Applied in expedition rewards.
        # - t2: 500 => 5.0%
        # - t3: 200 => 2.0%
        "key_drop_per_10000": {"t2": 500, "t3": 200},
        # When enabled, expeditions operate in a node-driven "D&D" mode (state machine).
        "dd_mode": False,
        # Injury/recovery knobs (ticks). Used by expedition resolve.
        "injury_ticks": 5,
        # When enabled, tick_runner will update world.stats with key economy counters from journals.
        # OFF by default to keep golden baseline stable.
        "track_key_economy": False,
        # When enabled, tick_runner will write ops/keys_economy_snapshot.json each tick.
        # OFF by default to keep golden baseline stable.
        "write_key_economy_snapshot": False,
    },
    "research": {
        # When enabled, research effects from research.json will apply to gameplay:
        # - production_mult_milli affects resource gain per tick
        # - troop_training_speed_milli affects training queue progress
        # - market_fee_reduction_bp reduces market fees
        # OFF by default to preserve baseline stability.
        "enable_effect_hooks": False,
    },
    "ui": {
        # UI/ops export flags (all default false to preserve baseline stability).
        # When enabled, tick_runner will write ops/replay_explain/ for battle reports.
        "write_replay_explain": False,
    },
    "vertical_slice": {
        "enabled": False,
        "profile": "vs1",
        "ui_hide": {
            "dao": True,
            "wallet": True,
            "shop": True,
            "research": True,
            "mafia": True
        }
    },
    "world_scale": {
        # Live beta tuning — map radius and NPC density without engine rewrite.
        "map_radius_default": 8,
        "map_radius_live": 12,
        "npc_camp_density_mult": 1.0,
        "max_players_soft_cap": 500,
    },
    "villagers": {
        "enabled": False,
        # Villagers are an optional Travian-like worker system. When enabled:
        # - Farm generates fractional villagers per tick (milli units)
        # - Players allocate workers across wood/clay/iron/food (milli sum=1000)
        # - Production is scaled by assigned workers
        "growth_per_farm_level_milli": 100,  # 0.1 villager per tick per farm level
        "max_villagers_per_village": 500,
        "default_alloc_milli": {"wood": 250, "clay": 250, "iron": 250, "food": 250},
    },
    "season": {
        # Season is a live ops contract: score, modifiers, and victory are data.
        # The tick_runner cadence rotates season_id; tools/season_end_v1.py writes exports + hall of fame.
        "victory": {
            "mode": "alliance_score",  # alliance_score | player_score
            "target_score": 5000,
        },
        "auto_freeze": False,
        # When enabled, tick_runner will evaluate end conditions and run season end ritual
        # (export + rewards + freeze) deterministically at tick boundaries.
        "auto_trigger": False,
        "auto_reset": False,
        "auto_archive": False,
        "reset_on_end": False,  # When enabled, reset_world_for_new_season will reset villages/resources/wars
        "write_archive": False,  # When enabled, archive_season will write to ops/season_archive/
        "force_end": False,  # Manual override to force season end
        # When present, season length in ticks for auto_trigger.
        "length_ticks": 0,
        # When enabled, tick_runner will append per-tick region dominance snapshots to ops/
        # and season_end_export will include time-weighted dominance.
        # OFF by default to keep golden baseline stable.
        "track_region_dominance": False,
        "reset_fields": {
            "villages": [],
            "players": [],
            "heroes": [],
            "world": [],
        },
        # Deterministic carry-over meta fields preserved across reset.
        "carry_over": {
            "badges": True,
            "reputation": True,
            "cosmetics": True,
        },
        "rewards": [],
        "modifiers": {
            # Multipliers applied deterministically at tick-time (no wall-clock).
            "resource_rate_mult_milli": 1000,
            "loot_mult_milli": 1000,
        },
        "hall_of_fame_keep": 50,
        # When enabled, tick_runner will write ops/season_objectives.json each tick.
        # OFF by default to keep golden baseline stable.
        "write_objectives": False,
    },
    "conflict": {
        # Optional world-conflict levers. Disabled by default to avoid changing existing balance.
        "upkeep": {
            "enabled": False,
            # Food upkeep per troop per tick.
            "food_per_unit": {"militia": 1, "archer": 2},
            # When enabled and food is insufficient, troops decay deterministically.
            "decay_when_starving": True,
        },
        "stagnation": {
            "enabled": False,
            # If a player has no accepted commands for this many ticks, apply penalty.
            "idle_ticks": 600,
            # Resource decay per idle tick (basis points; 100 = 1%). Applied to village resources.
            "decay_bp": 5,
        },
        "region_tax": {
            "enabled": False,
            # Tax rate in basis points (100 = 1%) collected from villages in non-owned regions.
            "tax_bp": 20,
        },
    },
    "dao": {
        # Production mode enables strict DAO constitution/delay gates.
        "production_mode": False,
        "enforce_constitution": False,
        "enforce_delay_window": False,
        "enact_delay_ticks": 0,
        "require_next_season": False,
        # Allowed proposal types when constitution is enforced.
        "allowed_types": ["PATCH_RULESET"],
    },
}


def _deep_merge(a: Any, b: Any) -> Any:
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            if k in out:
                out[k] = _deep_merge(out[k], v)
            else:
                out[k] = v
        return out
    return b


def load_world_config(workdir: str) -> Dict[str, Any]:
    """Load world_config.json from workdir and merge with defaults.

    Merge order (deterministic):
      DEFAULTS <- profile <- workdir overrides
    """
    wd = Path(workdir)
    p = wd / "world_config.json"
    if not p.exists():
        # Deep copy so callers that mutate nested config sections in place cannot
        # corrupt the DEFAULTS module global (a shallow dict(DEFAULTS) shares every
        # nested dict, which leaked mutations across workdirs and broke determinism).
        return copy.deepcopy(DEFAULTS)
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        obj = {}
    if not isinstance(obj, dict):
        obj = {}
    # Resolve profile (repo-scoped) before applying workdir overrides.
    prof_name = str(obj.get("profile") or DEFAULTS.get("profile") or "custom")
    prof = _load_profile(prof_name)
    # Merge onto a deep copy of DEFAULTS so the returned config never aliases the
    # module global's nested dicts. _deep_merge only creates fresh nested dicts for
    # keys present in BOTH operands; keys unique to DEFAULTS would otherwise stay
    # shared and let a caller's in-place mutation leak into every later load.
    merged = _deep_merge(copy.deepcopy(DEFAULTS), prof)
    merged = _deep_merge(merged, obj)
    if not isinstance(merged, dict):
        merged = copy.deepcopy(DEFAULTS)
    merged.setdefault("schema", "world_config_v1")
    return merged


def _load_profile(name: str) -> Dict[str, Any]:
    """Load a repo profile dict. Fail-closed to {}.

    Profiles are trusted config presets shipped with the repo.
    """
    nm = str(name or "custom")
    if nm in ("custom", "none", ""):
        return {}
    try:
        repo_root = Path(__file__).resolve().parents[2]
        p = repo_root / "game" / "config" / "world_profiles" / f"{nm}.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}
    return obj if isinstance(obj, dict) else {}


def save_world_config(workdir: str, cfg: Dict[str, Any]) -> None:
    wd = Path(workdir)
    p = wd / "world_config.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(cfg), encoding="utf-8")
