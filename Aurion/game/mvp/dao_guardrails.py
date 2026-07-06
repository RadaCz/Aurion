"""DAO guardrails (Phase 4).

Guardrails are deterministic validation rules layered on top of the base DAO
schema. They prevent governance from pushing parameters outside safe bounds or
spamming critical actions.

This module is intentionally side-effect free.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

from game.mvp.dao_schema import validate_proposal


@dataclass(frozen=True)
class DaoGuardrailsConfig:
    # Minimum ticks between accepted proposals of the same type.
    cooldown_ticks: int = 60

    # Hard bounds for PATCH_RULESET numeric fields.
    # These are conservative defaults; ruleset-specific bounds can override.
    tax_min: float = 0.0
    tax_max: float = 0.5
    cap_min: int = 0
    cap_max: int = 2_000_000
    season_length_min: int = 60
    season_length_max: int = 200_000

    # Bounds for DAO world_params patch (world.params).
    resource_rate_per_tick_min: int = 0
    resource_rate_per_tick_max: int = 10_000
    resource_cap_min: int = 0
    resource_cap_max: int = 50_000_000
    travel_time_ticks_min: int = 1
    travel_time_ticks_max: int = 10_000
    loot_percent_min: float = 0.0
    loot_percent_max: float = 10.0
    max_loot_percent_min: float = 0.0
    max_loot_percent_max: float = 10.0
    morale_damage_multiplier_min: float = 0.0
    morale_damage_multiplier_max: float = 10.0
    newbie_shield_ticks_min: int = 0
    newbie_shield_ticks_max: int = 10_000_000
    attack_cooldown_ticks_min: int = 0
    attack_cooldown_ticks_max: int = 10_000_000

    # War / market knobs (world.params).
    war_embargo_enabled_min: int = 0
    war_embargo_enabled_max: int = 1
    war_fatigue_attack_cooldown_bp_min: int = 0
    war_fatigue_attack_cooldown_bp_max: int = 100_000
    war_market_tax_bps_min: int = 0
    war_market_tax_bps_max: int = 100_000
    alliance_trade_fee_reduction_bp_min: int = 0
    alliance_trade_fee_reduction_bp_max: int = 100_000

    # Siege / fortification knobs (world.params).
    siege_enabled_min: int = 0
    siege_enabled_max: int = 1
    siege_lock_outgoing_enabled_min: int = 0
    siege_lock_outgoing_enabled_max: int = 1
    siege_min_ticks_min: int = 1
    siege_min_ticks_max: int = 10_000
    siege_wall_ticks_per_level_min: int = 0
    siege_wall_ticks_per_level_max: int = 10_000
    siege_max_extra_ticks_min: int = 0
    siege_max_extra_ticks_max: int = 100_000

    # Siege prep tools / campaign knobs (world.params).
    siege_prep_enabled_min: int = 0
    siege_prep_enabled_max: int = 1
    siege_prep_ladders_ticks_min: int = 0
    siege_prep_ladders_ticks_max: int = 1_000_000
    siege_prep_ram_start_ticks_min: int = 0
    siege_prep_ram_start_ticks_max: int = 1_000_000
    siege_prep_ram_every_ticks_min: int = 1
    siege_prep_ram_every_ticks_max: int = 1_000_000
    siege_prep_tower_ticks_min: int = 0
    siege_prep_tower_ticks_max: int = 1_000_000

    # Siege counterplay
    siege_sortie_enabled_min: int = 0
    siege_sortie_enabled_max: int = 1

    # World events governance bounds (world.params).
    world_events_cycle_ticks_min: int = 10
    world_events_cycle_ticks_max: int = 10_000_000
    world_events_window_offset_min: int = 0
    world_events_window_offset_max: int = 10_000_000

    # P2E payout snapshot knobs (ops-only artifacts).
    p2e_payout_units_winner_min: int = 0
    p2e_payout_units_winner_max: int = 10_000_000
    p2e_payout_units_runner_up_min: int = 0
    p2e_payout_units_runner_up_max: int = 10_000_000
    p2e_payout_top_n_min: int = 0
    p2e_payout_top_n_max: int = 100


    # Constitution (disabled by default for backward compatibility).
    enforce_constitution: bool = False
    allowed_types: tuple[str, ...] = (
        "PATCH_RULESET",
        "START_NEW_EPOCH",
    )
    # Enactment delay (ticks) and season boundary requirement.
    enforce_delay_window: bool = False
    enact_delay_ticks: int = 120
    require_next_season: bool = True


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate_proposal_guarded(
    *,
    proposal: Dict[str, Any],
    now_tick: int,
    last_accepted_by_type: Optional[Mapping[str, int]] = None,
    config: DaoGuardrailsConfig = DaoGuardrailsConfig(),
) -> None:
    """Validate proposal using base schema + guardrails.

    Raises ValueError on violation.
    """
    if not isinstance(now_tick, int) or now_tick < 0:
        raise ValueError("now_tick must be a non-negative int")

    validate_proposal(proposal)

    ptype = str(proposal.get("type"))

    if bool(config.enforce_constitution) and ptype not in set(config.allowed_types):
        raise ValueError(f"dao_type_not_allowed:{ptype}")
    last_map = dict(last_accepted_by_type or {})
    if ptype in last_map:
        last_tick = int(last_map[ptype])
        if (now_tick - last_tick) < int(config.cooldown_ticks):
            raise ValueError(f"dao_cooldown:{ptype}")

    if ptype != "PATCH_RULESET":
        # Optional: delay window enforcement for non-patch proposals is opt-in.
        if bool(config.enforce_delay_window):
            enact_tick = proposal.get("enact_tick")
            if not isinstance(enact_tick, int) or isinstance(enact_tick, bool):
                raise ValueError("dao_enact_tick_missing")
            if int(enact_tick) < int(now_tick) + int(config.enact_delay_ticks):
                raise ValueError("dao_enact_delay")
        return

    if bool(config.enforce_delay_window):
        enact_tick = proposal.get("enact_tick")
        if not isinstance(enact_tick, int) or isinstance(enact_tick, bool):
            raise ValueError("dao_enact_tick_missing")
        if int(enact_tick) < int(now_tick) + int(config.enact_delay_ticks):
            raise ValueError("dao_enact_delay")
        if bool(config.require_next_season):
            enact_season_id = proposal.get("enact_season_id")
            if not isinstance(enact_season_id, int) or isinstance(enact_season_id, bool):
                raise ValueError("dao_enact_season_missing")

    payload = proposal.get("payload") if isinstance(proposal.get("payload"), dict) else {}
    diff = payload.get("diff") if isinstance(payload.get("diff"), dict) else {}

    # taxes: numeric in [tax_min, tax_max]
    taxes = diff.get("taxes") if isinstance(diff.get("taxes"), dict) else {}
    for k, v in taxes.items():
        if not _is_number(v):
            raise ValueError(f"tax_not_number:{k}")
        fv = float(v)
        if fv < float(config.tax_min) or fv > float(config.tax_max):
            raise ValueError(f"tax_out_of_bounds:{k}")

    # caps: ints in [cap_min, cap_max]
    caps = diff.get("caps") if isinstance(diff.get("caps"), dict) else {}
    for k, v in caps.items():
        if not isinstance(v, int) or isinstance(v, bool):
            raise ValueError(f"cap_not_int:{k}")
        if int(v) < int(config.cap_min) or int(v) > int(config.cap_max):
            raise ValueError(f"cap_out_of_bounds:{k}")

    if "season_length" in diff:
        v = diff.get("season_length")
        if not isinstance(v, int) or isinstance(v, bool):
            raise ValueError("season_length_not_int")
        if int(v) < int(config.season_length_min) or int(v) > int(config.season_length_max):
            raise ValueError("season_length_out_of_bounds")

    wp = diff.get("world_params") if isinstance(diff.get("world_params"), dict) else None
    if isinstance(wp, dict):
        # Validate only known keys; fail-closed on unknown.
        allowed = {
            "resource_rate_per_tick",
            "resource_cap",
            "travel_time_ticks",
            "travel_speed_multiplier",
            "loot_percent",
            "max_loot_percent",
            "morale_damage_multiplier",
            "newbie_shield_ticks",
            "attack_cooldown_ticks",
            "war_embargo_enabled",
            "war_fatigue_attack_cooldown_bp",
            "war_market_tax_bps",
            "alliance_trade_fee_reduction_bp",
            "siege_enabled",
            "siege_lock_outgoing_enabled",
            "siege_min_ticks",
            "siege_wall_ticks_per_level",
            "siege_max_extra_ticks",
            "siege_prep_enabled",
            "siege_prep_ladders_ticks",
            "siege_prep_ram_start_ticks",
            "siege_prep_ram_every_ticks",
            "siege_prep_tower_ticks",
            "siege_sortie_enabled",
            "war_conquer_village_points",
            "war_timelines_enabled",
            "world_events_enabled",
            "world_events_calendar_enabled",
            "world_events_cycle_ticks",
            "world_events_allowed_ids",
            "world_events_window_start_offset_ticks",
            "world_events_window_end_offset_ticks",
            "constitution_snapshot_enabled",
            "season_lock_enabled",
            "p2e_payout_enabled",
            "p2e_payout_units_winner",
            "p2e_payout_units_runner_up",
            "p2e_payout_top_n",
        }
        for k in wp.keys():
            if str(k) not in allowed:
                raise ValueError(f"world_param_unknown:{k}")
        if "resource_rate_per_tick" in wp:
            v = wp.get("resource_rate_per_tick")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("resource_rate_per_tick_not_int")
            if int(v) < int(config.resource_rate_per_tick_min) or int(v) > int(config.resource_rate_per_tick_max):
                raise ValueError("resource_rate_per_tick_out_of_bounds")
        if "resource_cap" in wp:
            v = wp.get("resource_cap")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("resource_cap_not_int")
            if int(v) < int(config.resource_cap_min) or int(v) > int(config.resource_cap_max):
                raise ValueError("resource_cap_out_of_bounds")
        if "travel_time_ticks" in wp:
            v = wp.get("travel_time_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("travel_time_ticks_not_int")
            if int(v) < int(config.travel_time_ticks_min) or int(v) > int(config.travel_time_ticks_max):
                raise ValueError("travel_time_ticks_out_of_bounds")
        if "loot_percent" in wp:
            v = wp.get("loot_percent")
            if not _is_number(v):
                raise ValueError("loot_percent_not_number")
            if float(v) < float(config.loot_percent_min) or float(v) > float(config.loot_percent_max):
                raise ValueError("loot_percent_out_of_bounds")
        if "max_loot_percent" in wp:
            v = wp.get("max_loot_percent")
            if not _is_number(v):
                raise ValueError("max_loot_percent_not_number")
            if float(v) < float(config.max_loot_percent_min) or float(v) > float(config.max_loot_percent_max):
                raise ValueError("max_loot_percent_out_of_bounds")
        if "morale_damage_multiplier" in wp:
            v = wp.get("morale_damage_multiplier")
            if not _is_number(v):
                raise ValueError("morale_damage_multiplier_not_number")
            if float(v) < float(config.morale_damage_multiplier_min) or float(v) > float(config.morale_damage_multiplier_max):
                raise ValueError("morale_damage_multiplier_out_of_bounds")
        if "newbie_shield_ticks" in wp:
            v = wp.get("newbie_shield_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("newbie_shield_ticks_not_int")
            if int(v) < int(config.newbie_shield_ticks_min) or int(v) > int(config.newbie_shield_ticks_max):
                raise ValueError("newbie_shield_ticks_out_of_bounds")
        if "attack_cooldown_ticks" in wp:
            v = wp.get("attack_cooldown_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("attack_cooldown_ticks_not_int")
            if int(v) < int(config.attack_cooldown_ticks_min) or int(v) > int(config.attack_cooldown_ticks_max):
                raise ValueError("attack_cooldown_ticks_out_of_bounds")

        if "war_embargo_enabled" in wp:
            v = wp.get("war_embargo_enabled")
            if isinstance(v, bool):
                iv = 1 if v else 0
            elif isinstance(v, int) and not isinstance(v, bool):
                iv = int(v)
            else:
                raise ValueError("war_embargo_enabled_not_int_or_bool")
            if int(iv) < int(config.war_embargo_enabled_min) or int(iv) > int(config.war_embargo_enabled_max):
                raise ValueError("war_embargo_enabled_out_of_bounds")

        if "war_fatigue_attack_cooldown_bp" in wp:
            v = wp.get("war_fatigue_attack_cooldown_bp")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("war_fatigue_attack_cooldown_bp_not_int")
            if int(v) < int(config.war_fatigue_attack_cooldown_bp_min) or int(v) > int(config.war_fatigue_attack_cooldown_bp_max):
                raise ValueError("war_fatigue_attack_cooldown_bp_out_of_bounds")

        if "war_market_tax_bps" in wp:
            v = wp.get("war_market_tax_bps")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("war_market_tax_bps_not_int")
            if int(v) < int(config.war_market_tax_bps_min) or int(v) > int(config.war_market_tax_bps_max):
                raise ValueError("war_market_tax_bps_out_of_bounds")

        if "alliance_trade_fee_reduction_bp" in wp:
            v = wp.get("alliance_trade_fee_reduction_bp")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("alliance_trade_fee_reduction_bp_not_int")
            if int(v) < int(config.alliance_trade_fee_reduction_bp_min) or int(v) > int(config.alliance_trade_fee_reduction_bp_max):
                raise ValueError("alliance_trade_fee_reduction_bp_out_of_bounds")

        if "siege_enabled" in wp:
            v = wp.get("siege_enabled")
            # Backward compatibility: bool is accepted but coerced to 0/1.
            if isinstance(v, bool):
                vv = 1 if v else 0
            else:
                vv = v
            if not isinstance(vv, int) or isinstance(vv, bool):
                raise ValueError("siege_enabled_not_int")
            if int(vv) < int(config.siege_enabled_min) or int(vv) > int(config.siege_enabled_max):
                raise ValueError("siege_enabled_out_of_bounds")
        if "siege_lock_outgoing_enabled" in wp:
            v = wp.get("siege_lock_outgoing_enabled")
            if isinstance(v, bool):
                vv = 1 if v else 0
            else:
                vv = v
            if not isinstance(vv, int) or isinstance(vv, bool):
                raise ValueError("siege_lock_outgoing_enabled_not_int")
            if int(vv) < int(config.siege_lock_outgoing_enabled_min) or int(vv) > int(config.siege_lock_outgoing_enabled_max):
                raise ValueError("siege_lock_outgoing_enabled_out_of_bounds")

        if "siege_prep_enabled" in wp:
            v = wp.get("siege_prep_enabled")
            if isinstance(v, bool):
                vv = 1 if v else 0
            else:
                vv = v
            if not isinstance(vv, int) or isinstance(vv, bool):
                raise ValueError("siege_prep_enabled_not_int")
            if int(vv) < int(config.siege_prep_enabled_min) or int(vv) > int(config.siege_prep_enabled_max):
                raise ValueError("siege_prep_enabled_out_of_bounds")

        if "siege_prep_ladders_ticks" in wp:
            v = wp.get("siege_prep_ladders_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("siege_prep_ladders_ticks_not_int")
            if int(v) < int(config.siege_prep_ladders_ticks_min) or int(v) > int(config.siege_prep_ladders_ticks_max):
                raise ValueError("siege_prep_ladders_ticks_out_of_bounds")

        if "siege_prep_ram_start_ticks" in wp:
            v = wp.get("siege_prep_ram_start_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("siege_prep_ram_start_ticks_not_int")
            if int(v) < int(config.siege_prep_ram_start_ticks_min) or int(v) > int(config.siege_prep_ram_start_ticks_max):
                raise ValueError("siege_prep_ram_start_ticks_out_of_bounds")

        if "siege_prep_ram_every_ticks" in wp:
            v = wp.get("siege_prep_ram_every_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("siege_prep_ram_every_ticks_not_int")
            if int(v) < int(config.siege_prep_ram_every_ticks_min) or int(v) > int(config.siege_prep_ram_every_ticks_max):
                raise ValueError("siege_prep_ram_every_ticks_out_of_bounds")

        if "siege_prep_tower_ticks" in wp:
            v = wp.get("siege_prep_tower_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("siege_prep_tower_ticks_not_int")
            if int(v) < int(config.siege_prep_tower_ticks_min) or int(v) > int(config.siege_prep_tower_ticks_max):
                raise ValueError("siege_prep_tower_ticks_out_of_bounds")

        if "siege_sortie_enabled" in wp:
            v = wp.get("siege_sortie_enabled")
            if isinstance(v, bool):
                vv = 1 if v else 0
            else:
                vv = v
            if not isinstance(vv, int) or isinstance(vv, bool):
                raise ValueError("siege_sortie_enabled_not_int")
            if int(vv) < int(config.siege_sortie_enabled_min) or int(vv) > int(config.siege_sortie_enabled_max):
                raise ValueError("siege_sortie_enabled_out_of_bounds")

        if "siege_min_ticks" in wp:
            v = wp.get("siege_min_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("siege_min_ticks_not_int")
            if int(v) < int(config.siege_min_ticks_min) or int(v) > int(config.siege_min_ticks_max):
                raise ValueError("siege_min_ticks_out_of_bounds")

        if "siege_wall_ticks_per_level" in wp:
            v = wp.get("siege_wall_ticks_per_level")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("siege_wall_ticks_per_level_not_int")
            if int(v) < int(config.siege_wall_ticks_per_level_min) or int(v) > int(config.siege_wall_ticks_per_level_max):
                raise ValueError("siege_wall_ticks_per_level_out_of_bounds")

        if "siege_max_extra_ticks" in wp:
            v = wp.get("siege_max_extra_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("siege_max_extra_ticks_not_int")
            if int(v) < int(config.siege_max_extra_ticks_min) or int(v) > int(config.siege_max_extra_ticks_max):
                raise ValueError("siege_max_extra_ticks_out_of_bounds")
        if "war_conquer_village_points" in wp:
            v = wp.get("war_conquer_village_points")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("war_conquer_village_points_not_int")
            if int(v) < 0 or int(v) > 10_000_000:
                raise ValueError("war_conquer_village_points_out_of_bounds")
        if "war_timelines_enabled" in wp:
            v = wp.get("war_timelines_enabled")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("war_timelines_enabled_not_int")
            if int(v) not in (0, 1):
                raise ValueError("war_timelines_enabled_not_0_1")

        if "world_events_enabled" in wp:
            v = wp.get("world_events_enabled")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("world_events_enabled_not_int")
            if int(v) not in (0, 1):
                raise ValueError("world_events_enabled_out_of_bounds")

        if "world_events_calendar_enabled" in wp:
            v = wp.get("world_events_calendar_enabled")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("world_events_calendar_enabled_not_int")
            if int(v) not in (0, 1):
                raise ValueError("world_events_calendar_enabled_out_of_bounds")

        if "constitution_snapshot_enabled" in wp:
            v = wp.get("constitution_snapshot_enabled")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("constitution_snapshot_enabled_not_int")
            if int(v) not in (0, 1):
                raise ValueError("constitution_snapshot_enabled_out_of_bounds")

        if "season_lock_enabled" in wp:
            v = wp.get("season_lock_enabled")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("season_lock_enabled_not_int")
            if int(v) not in (0, 1):
                raise ValueError("season_lock_enabled_out_of_bounds")

        if "p2e_payout_enabled" in wp:
            v = wp.get("p2e_payout_enabled")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("p2e_payout_enabled_not_int")
            if int(v) not in (0, 1):
                raise ValueError("p2e_payout_enabled_out_of_bounds")

        if "p2e_payout_units_winner" in wp:
            v = wp.get("p2e_payout_units_winner")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("p2e_payout_units_winner_not_int")
            if int(v) < int(config.p2e_payout_units_winner_min) or int(v) > int(config.p2e_payout_units_winner_max):
                raise ValueError("p2e_payout_units_winner_out_of_bounds")

        if "p2e_payout_units_runner_up" in wp:
            v = wp.get("p2e_payout_units_runner_up")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("p2e_payout_units_runner_up_not_int")
            if int(v) < int(config.p2e_payout_units_runner_up_min) or int(v) > int(config.p2e_payout_units_runner_up_max):
                raise ValueError("p2e_payout_units_runner_up_out_of_bounds")

        if "p2e_payout_top_n" in wp:
            v = wp.get("p2e_payout_top_n")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("p2e_payout_top_n_not_int")
            if int(v) < int(config.p2e_payout_top_n_min) or int(v) > int(config.p2e_payout_top_n_max):
                raise ValueError("p2e_payout_top_n_out_of_bounds")

        if "world_events_cycle_ticks" in wp:
            v = wp.get("world_events_cycle_ticks")
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError("world_events_cycle_ticks_not_int")
            if int(v) < int(config.world_events_cycle_ticks_min) or int(v) > int(config.world_events_cycle_ticks_max):
                raise ValueError("world_events_cycle_ticks_out_of_bounds")

        # Allowed ids must be a non-empty list of known event ids.
        if "world_events_allowed_ids" in wp:
            v = wp.get("world_events_allowed_ids")
            if not isinstance(v, list):
                raise ValueError("world_events_allowed_ids_not_list")
            ids = []
            for it in v:
                if not isinstance(it, str) or not it:
                    raise ValueError("world_events_allowed_ids_bad")
                ids.append(str(it))
            if not ids:
                raise ValueError("world_events_allowed_ids_empty")
            # Known ids are defined in world_events_v1 catalog.
            known = {"BLOOD_MOON", "HARVEST_FEST", "SHADOW_MARKET", "FORTRESS_WEEK"}
            for it in ids:
                if it not in known:
                    raise ValueError(f"world_events_allowed_id_unknown:{it}")

        if ("world_events_window_start_offset_ticks" in wp) or ("world_events_window_end_offset_ticks" in wp):
            s = wp.get("world_events_window_start_offset_ticks", 0)
            e = wp.get("world_events_window_end_offset_ticks", 0)
            if (not isinstance(s, int)) or isinstance(s, bool):
                raise ValueError("world_events_window_start_not_int")
            if (not isinstance(e, int)) or isinstance(e, bool):
                raise ValueError("world_events_window_end_not_int")
            if int(s) < int(config.world_events_window_offset_min) or int(s) > int(config.world_events_window_offset_max):
                raise ValueError("world_events_window_start_out_of_bounds")
            if int(e) < int(config.world_events_window_offset_min) or int(e) > int(config.world_events_window_offset_max):
                raise ValueError("world_events_window_end_out_of_bounds")
            if int(e) < int(s):
                raise ValueError("world_events_window_bad_range")
