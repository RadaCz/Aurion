# Aurion Test Suite Report (from TEST_MANIFEST.json)
Generated from `tests/TEST_MANIFEST.json`.

- Files: **626**
- Tests: **964**

## Category distribution (heuristic)
- **economy**: 28 (2.9%)
- **historical**: 57 (5.9%)
- **laws**: 842 (87.3%)
- **loops**: 37 (3.8%)

## Risk / noise signals
- snapshot_like tests: **594** (61.6%)
- tests with <=1 assert and 0 raises: **212** (22.0%)
- long tests (>=200 LOC): **3** (0.3%)
- implicit tests (0 asserts and 0 raises): **15** (1.6%)

## Top 25 longest tests (by LOC)
| file | function | loc | asserts | raises | snapshot_like | category |
|---|---|---|---|---|---|---|
| tests/test_alliance_wars_endpoint.py | test_alliance_wars_endpoint_basic | 254 | 15 | 1 | false | laws |
| tests/test_game_demo_market_alliance_e2e.py | test_alliance_and_market_e2e | 237 | 35 | 0 | true | laws |
| tests/test_leaderboard_moves_after_actions.py | test_leaderboard_moves_after_actions | 202 | 10 | 0 | true | laws |
| tests/test_npc_tier_affects_loot_and_defense.py | test_npc_tier_affects_loot_and_defense | 184 | 8 | 0 | true | laws |
| tests/test_pvp_reject_codes_surface.py | test_pvp_reject_codes_surface | 180 | 9 | 0 | true | laws |
| tests/test_scout_reduces_travel_time_deterministically.py | test_scout_reduces_travel_time_deterministically | 167 | 22 | 0 | true | laws |
| tests/test_npc_kinds_affect_outcome.py | test_npc_kinds_affect_outcome | 166 | 5 | 0 | true | laws |
| tests/test_two_player_playtest_logic.py | test_two_player_playtest_generates_report_and_replay | 161 | 16 | 0 | true | laws |
| tests/test_public_alpha_http_flow.py | test_public_alpha_http_flow | 158 | 22 | 0 | true | laws |
| tests/test_tutorial_questline_v2.py | test_new_completion_types_progress | 153 | 17 | 0 | false | laws |
| tests/test_buildings_effects.py | test_wall_increases_defense_in_battle | 148 | 5 | 0 | true | laws |
| tests/test_battle_spell_gate_cooldown.py | test_battle_spell_cooldown_blocks_second_cast | 139 | 9 | 0 | true | laws |
| tests/test_reports_recent_endpoint.py | test_reports_recent_endpoint_basic | 126 | 7 | 1 | false | laws |
| tests/test_ux_onboarding_objectives.py | test_ux_onboarding_and_objectives_progress_and_daily_reset | 126 | 14 | 0 | true | laws |
| tests/test_dungeon_tactic_affects_battle.py | test_hold_vs_breach_losses_difference | 123 | 2 | 0 | true | laws |
| tests/test_shards_crafting_loop.py | test_shards_salvage_then_craft_succeeds | 119 | 8 | 0 | true | laws |
| tests/test_build_costs_and_queue.py | test_build_costs_and_queue | 117 | 11 | 0 | true | laws |
| tests/test_dungeons_recent_uses_runs_ssot.py | test_dungeons_recent_uses_runs_ssot | 115 | 26 | 0 | false | laws |
| tests/test_quest_rewards_idempotent.py | test_quest_rewards_idempotent | 113 | 11 | 0 | true | laws |
| tests/test_battle_v1_deterministic.py | test_battle_v1_different_tactic_produces_different_outcome | 110 | 1 | 0 | true | laws |
| tests/test_progress_pressure_v1.py | test_progress_pressure_stagnation_storage_full_unused_key_high_v1 | 110 | 13 | 0 | false | laws |
| tests/test_core_artifact_written_requires_hash_change.py | test_artifact_written_requires_hash_change_for_product_items | 109 | 11 | 0 | true | loops |
| tests/test_scoreboard_verify_orchestrates_reports_and_truth.py | test_scoreboard_verify_writes_reports_and_truth_deterministically | 109 | 26 | 0 | true | laws |
| tests/test_oracle_backlog_item_has_required_policy_fields.py | test_oracle_backlog_item_has_required_policy_fields | 107 | 13 | 0 | true | laws |
| tests/test_dungeon_reward_mints_hero_gear_with_rarity_v1.py | test_dungeon_reward_mints_hero_gear_with_rarity_v1 | 105 | 6 | 2 | true | laws |

## Top 25 snapshot-like tests with low asserts (<=1, no raises)
| file | function | loc | asserts | raises | snapshot_like | category |
|---|---|---|---|---|---|---|
| tests/test_battle_v1_deterministic.py | test_battle_v1_different_tactic_produces_different_outcome | 110 | 1 | 0 | true | laws |
| tests/test_siege_counters_apply.py | test_ram_vs_wall_tag_defender | 62 | 1 | 0 | true | laws |
| tests/test_production_building_multipliers.py | test_production_building_multipliers | 60 | 1 | 0 | true | laws |
| tests/test_siege_counters_apply.py | test_catapult_vs_defense_structures_tag_defender | 58 | 1 | 0 | true | laws |
| tests/test_smoke_lane_contract.py | test_smoke_t0_does_not_boot_http_servers | 48 | 1 | 0 | true | laws |
| tests/test_test_naming_contract.py | test_test_file_name_implies_required_markers | 44 | 0 | 0 | true | laws |
| tests/test_expedition_ledger_v1.py | test_expedition_scene_chain_deterministic | 40 | 1 | 0 | true | laws |
| tests/test_nondeterminism_contract_blockers_only_v257.py | test_nondeterminism_objective_ignores_warnings | 40 | 1 | 0 | true | laws |
| tests/test_hero_b_sprint.py | test_b_sprint_perk_modifiers_flag_affects_production | 37 | 1 | 0 | true | laws |
| tests/test_salvage_v1.py | test_crafting_consumes_shards_deterministic | 37 | 1 | 0 | true | laws |
| tests/test_test_manifest_v1.py | test_historical_experiment_tests_have_docstring_contract_v1 | 36 | 1 | 0 | true | laws |
| tests/test_idle_penalty_decays_resources.py | test_idle_penalty_decays_resources | 34 | 1 | 0 | true | laws |
| tests/test_scoreboard_deterministic.py | test_scoreboard_write_deterministic | 34 | 1 | 0 | true | laws |
| tests/test_dungeon_raid_requires_key.py | test_dungeon_raid_with_key_succeeds | 33 | 1 | 0 | true | laws |
| tests/test_production_engine_truth_v1.py | test_production_engine_deterministic_v1 | 33 | 1 | 0 | true | laws |
| tests/test_production_engine_truth_v1.py | test_production_engine_research_effect_v1 | 33 | 1 | 0 | true | laws |
| tests/test_impulse_generator.py | test_impulse_generator_respects_max_limit | 32 | 1 | 0 | true | laws |
| tests/test_json_sort_keys_guard.py | test_persisted_json_must_use_sort_keys_true | 32 | 1 | 0 | true | laws |
| tests/test_research_busy_rejects_second_start_v1.py | test_research_busy_rejects_second_start_v1 | 32 | 1 | 0 | true | laws |
| tests/test_craft_hardening.py | test_recipe_schema_strict | 31 | 1 | 0 | true | laws |
| tests/test_dungeon_raid_requires_key.py | test_dungeon_raid_tier3_requires_key | 31 | 1 | 0 | true | laws |
| tests/test_production_engine_truth_v1.py | test_production_engine_perk_effect_v1 | 31 | 1 | 0 | true | laws |
| tests/test_craft_hardening.py | test_craft_report_written | 30 | 1 | 0 | true | laws |
| tests/test_production_engine_truth_v1.py | test_production_engine_building_effect_v1 | 30 | 1 | 0 | true | laws |
| tests/test_salvage_v1.py | test_shards_cannot_go_negative | 30 | 1 | 0 | true | laws |

## All tests with 0 asserts and 0 raises (implicit)
| file | function | loc | asserts | raises | snapshot_like | category |
|---|---|---|---|---|---|---|
| tests/test_ui_no_inline_onclick_in_modules.py | test_no_inline_onclick_in_modules | 45 | 0 | 0 | false | laws |
| tests/test_test_naming_contract.py | test_test_file_name_implies_required_markers | 44 | 0 | 0 | true | laws |
| tests/test_no_bare_except_in_game_mvp.py | test_no_bare_except_in_game_mvp | 34 | 0 | 0 | false | historical |
| tests/test_core_lock.py | test_core_no_unordered_dict_iteration | 28 | 0 | 0 | false | laws |
| tests/test_ui_hud_daily_source.py | test_ui_hud_daily_source | 28 | 0 | 0 | false | loops |
| tests/test_core_no_try_without_catch_in_ui.py | test_no_try_without_catch_in_ui_modules | 26 | 0 | 0 | false | laws |
| tests/test_truth_schema_extended_files.py | test_truth_schema_extended_files_written_with_schema_version | 24 | 0 | 0 | false | laws |
| tests/test_truth_schema_governance.py | test_truth_docs_have_schema_version_after_init | 14 | 0 | 0 | true | laws |
| tests/test_dao_world_events_law_proposals.py | test_dao_world_events_cycle_and_window_accepts_valid | 11 | 0 | 0 | false | historical |
| tests/test_smoke_fast_suite.py | test_smoke_fast_suite | 8 | 0 | 0 | false | laws |
| tests/test_economy_governor_v1.py | test_economy_state_schema_valid | 7 | 0 | 0 | true | laws |
| tests/test_season_v1.py | test_season_schema_valid | 7 | 0 | 0 | true | laws |
| tests/test_dao_v1.py | test_dao_proposal_schema_valid | 5 | 0 | 0 | true | laws |
| tests/test_dao_governance_v1.py | test_dao_proposal_schema_valid | 3 | 0 | 0 | true | laws |
| tests/test_studio_intake_cli_import.py | test_intake_cli_importable | 3 | 0 | 0 | false | historical |
