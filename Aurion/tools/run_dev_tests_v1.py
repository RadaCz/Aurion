#!/usr/bin/env python
"""Default developer test lane (~3–8 min): product + core gates, no legacy/longrun/ops.

Full monolith (2475+) is for weekly / pre-release only:
  python -m pytest -n auto -q --run-legacy --run-longrun --run-ops --run-ui

Release candidate:
  python -m tools.release_candidate_gate_v1
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_DEV_GLOBS = (
    "tests/test_forbidden_patterns.py",
    "tests/test_play*.py",
    "tests/test_player*.py",
    "tests/test_golden_loop*.py",
    "tests/test_freeze_manifest_verify.py",
    "tests/test_player_flow*.py",
    "tests/test_ui_home_route_v1.py",
    "tests/test_ui_world_route_v1.py",
    "tests/test_release_candidate_gate_v1.py",
    "tests/test_cmd_root_budget_v1.py",
    "tests/test_suite_tiers_v1.py",
    # 2026-07-20: the CONTRACT guards were never in this lane, so every guard written
    # against GAME_CONTRACT (and every write/read guard from the progression sweep) only
    # ran when someone invoked it by hand. A guard that does not run is not a guard.
    # 35 files / 80 tests / ~3 min, all green when added.
    "tests/test_contract*.py",
    "tests/test_docs_truth_milestones_v1.py",
    "tests/test_version_truth.py",
    "tests/test_docs_current_version.py",
    "tests/test_portal*.py",
    "tests/test_studio*.py",
    "tests/test_session*.py",
    "tests/test_mafia_surface_v1.py",
    "tests/test_implementation_todo_v1.py",
    "tests/test_implementation_todo_v2.py",
    "tests/test_implementation_todo_v3.py",
    "tests/test_implementation_todo_v4.py",
    "tests/test_implementation_todo_v5.py",
    "tests/test_implementation_todo_v6.py",
    "tests/test_implementation_todo_v7.py",
    "tests/test_implementation_todo_v8.py",
    "tests/test_implementation_todo_v8b_layout_onboard.py",
    "tests/test_backend_frontend_gap_v1.py",
    "tests/test_implementation_todo_v9.py",
    "tests/test_vertical_slice_combat_v1.py",
    "tests/test_vertical_slice_e2e_v1.py",
    "tests/test_play_premium_wiring_v1.py",
    "tests/test_travian_shell_v1.py",
    "tests/test_implementation_todo_v10.py",
    "tests/test_implementation_todo_v11.py",
    "tests/test_expedition_dungeon_ui_v1.py",
    # B9 / Lesson 6 (2026-07-26): dungeon core-mechanic tests (gear damage, dungeon clear, raid
    # resolution, key drop) were OUTSIDE the lane, so B1's replay-location move rotted 3 of them red
    # across sessions unseen. They are on the critical path — glob them all so the next replay/key move
    # is caught immediately.
    "tests/test_dungeon*.py",
    # Lesson 6 hardening (2026-07-27): the full pytest found 26 reds that had silently rotted OUTSIDE
    # this lane after train-wave / diet / tier-ladder changes. Glob the battle-report class, the
    # experience bots, and the squad-gear + onboarding slices into the lane so the next report/UI/economy
    # move is caught HERE, not a week later in the full suite. (depth_loop is held for a tier-ladder
    # decision and is added once green.)
    "tests/test_battle_v1_*.py",
    "tests/test_raid_loot_pays_meaningful_share_v1.py",
    "tests/test_pvp_attack_creates_report_and_replay_link_v1.py",
    "tests/test_world_v1_*_tool_smoke.py",
    "tests/test_confused_player_bot_v1.py",
    "tests/test_boredom_proxy_bot_v1.py",
    "tests/test_first_screen_reward_visibility_gate_v1.py",
    "tests/test_auto_closed_alpha_candidate_v1.py",
    "tests/test_d3_squad_gear_vertical_slice_v1.py",
    "tests/test_onboarding_all_steps_v1.py",
    "tests/test_playable_beta_gate_v1.py",
    "tests/test_human_playtest_wiring_v1.py",
    "tests/test_test_manifest_v1.py",
    "tests/test_architecture_map_up_to_date_v1.py",
    "tests/test_mafia_read_route_v1.py",
    "tests/test_open_beta_final_v690_v1.py",
    "tests/test_open_beta_browser*.py",
    "tests/test_kingdom_hub_v691_v1.py",
    "tests/test_quick_action_preflight_v1.py",
    "tests/test_bottom_nav_more_v1.py",
    "tests/test_active_orders_hierarchy_v1.py",
    "tests/test_train_button_costs_v1.py",
    "tests/test_report_same_target_actions_v1.py",
    "tests/test_research_locked_screen_v1.py",
    "tests/test_nav_tabs_are_buttons_v1.py",
    "tests/test_map_filter_counts_v1.py",
    "tests/test_nav_more_visibility_v1.py",
    "tests/test_train_validation_v1.py",
    "tests/test_scene_context_contract_v1.py",
    "tests/test_army_per_unit_training_gate_v1.py",
    "tests/test_forge_unlocks_research_v1.py",
    "tests/test_forge_identity_v1.py",
    "tests/test_crop_field_identity_v1.py",
    "tests/test_village_readability_v1.py",
    "tests/test_building_catalog_single_source_v1.py",
    "tests/test_no_phantom_buildings_v1.py",
    "tests/test_single_food_building_v1.py",
    "tests/test_hero_gear_slots_reconciled_v1.py",
    "tests/test_topbar_scroll_feedback_v1.py",
    "tests/test_village_welcome_back_v1.py",
    "tests/test_resource_bar_eta_v1.py",
    "tests/test_village_priority_alerts_v1.py",
    "tests/test_village_build_focus_v1.py",
    "tests/test_village_building_art_v1.py",
    "tests/test_no_port_toctou_v1.py",
    "tests/test_gear_before_after_surfacing_v1.py",
    "tests/test_expedition_hall_offers_v1.py",
    "tests/test_village_merged_scene_v1.py",
    "tests/test_village_sprites_v1.py",
    "tests/test_village_warm_ui_v1.py",
    "tests/test_inspector_effect_hint_v1.py",
    "tests/test_i18n_missing_keys_v1.py",
    "tests/test_village_rally_strip_null_guard_v1.py",
    "tests/test_kingdom_social_rival_format_v1.py",
    "tests/test_economy_pressure_i18n_v1.py",
    "tests/test_social_headline_i18n_v1.py",
    "tests/test_governance_surface_i18n_v1.py",
    "tests/test_tester_packet_export_v1.py",
    "tests/test_alliance_season_i18n_v1.py",
    "tests/test_midgame_surface_i18n_v1.py",
    "tests/test_combat_headline_target_name_v1.py",
    "tests/test_public_demo_zip_deterministic.py",
    "tests/test_claim_reward_exactly_once_v1.py",
    "tests/test_alliance_hub_roster_shape_v1.py",
    "tests/test_quest_market_accepted_field_v1.py",
    "tests/test_pending_build_feedback_v1.py",
    "tests/test_reject_hint_crop_field_naming_v1.py",
    "tests/test_status_production_truth_v1.py",
    "tests/test_map_mission_no_scouts_honest_v1.py",
    "tests/test_economy_upkeep_ratchet_bounds_v1.py",
    "tests/test_army_unlock_card_honest_v1.py",
    "tests/test_production_villager_floor_v1.py",
    "tests/test_expedition_awaken_in_place_v1.py",
    "tests/test_workdir_persistence_winerr5_retry_v1.py",
    "tests/test_target_deck_rival_village_name_v1.py",
    "tests/test_combat_headline_rival_village_name_v1.py",
    "tests/test_commander_readability_and_tactics_simplify_v1.py",
    "tests/test_raid_win_hero_xp_v1.py",
    "tests/test_combat_outcome_hero_xp_line_v1.py",
    "tests/test_squad_flow_contextual_cta_v1.py",
    "tests/test_toast_replay_overlap_v1.py",
    "tests/test_dead_empty_spaces_v1.py",
    "tests/test_builders_idle_no_flicker_v1.py",
    "tests/test_dungeon_raid_modal_dismiss_v1.py",
    "tests/test_ops_rate_limiter_v1.py",
    "tests/test_granary_building_v1.py",
    "tests/test_marketplace_building_v1.py",
    "tests/test_market_building_gate_v1.py",
    "tests/test_market_ui_gate_v1.py",
    "tests/test_granary_food_cap_v1.py",
    "tests/test_resource_bar_food_cap_v1.py",
    "tests/test_status_multi_village_v1.py",
    "tests/test_village_switcher_ui_v1.py",
    "tests/test_scout_recommendation_not_clamped_to_current_army_v1.py",
    "tests/test_combat_modal_tab_switch_dismiss_v1.py",
    "tests/test_player_raid_win_hero_xp_wiring_v1.py",
    "tests/test_first_win_loot_floor_v1.py",
    "tests/test_ui_unification_v1.py",
)


def _collect_paths() -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for pattern in _DEV_GLOBS:
        for p in sorted(ROOT.glob(pattern)):
            if p.is_file() and p.suffix == ".py":
                rel = p.relative_to(ROOT).as_posix()
                if rel not in seen:
                    seen.add(rel)
                    out.append(rel)
    return out


def main() -> int:
    paths = _collect_paths()
    if not paths:
        print("[dev-tests] ERROR: no test files matched dev globs", file=sys.stderr)
        return 2
    args = [
        sys.executable,
        "-m",
        "pytest",
        *paths,
        "-q",
        "--run-ui",
        *sys.argv[1:],
    ]
    print(f"[dev-tests] {len(paths)} files (legacy/longrun/ops excluded by conftest)")
    rc = subprocess.call(args, cwd=str(ROOT))
    if rc == 0:
        print("[dev-tests] OK — after adding tests run: python -m tools.tests_manifest")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
