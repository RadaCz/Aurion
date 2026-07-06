# Test naming + markers audit

Generated: 2026-02-07T18:12:09.595933Z

This file is generated to make it easy to spot misleading names (e.g. `_smoke` without `@pytest.mark.smoke`).

| Test file | Markers |
|---|---|
| `test_15min_playtest_loop.py` | `t1` |
| `test_alliance_join_leave_roster.py` | `` |
| `test_alliance_objective_progress_and_rewards.py` | `` |
| `test_alliance_permissions.py` | `` |
| `test_alliance_treasury_spend_command.py` | `` |
| `test_alliance_v1.py` | `` |
| `test_alliance_wars_endpoint.py` | `` |
| `test_api_alias_endpoints.py` | `api, slow_io` |
| `test_api_projection_no_truth_writes.py` | `api` |
| `test_artifact_hash_naming_collision.py` | `smoke` |
| `test_artifact_hash_no_silent_failures.py` | `smoke` |
| `test_artifact_written_requires_hash_change_for_product_items.py` | `smoke` |
| `test_assets_manifest_valid.py` | `` |
| `test_autopatch_ops_policy_patch.py` | `` |
| `test_autopatch_schema_proposal.py` | `` |
| `test_autopatch_test_plan_patch.py` | `` |
| `test_autopatch_truth_canonical_patch_proposal.py` | `` |
| `test_backlog_loop_cli.py` | `` |
| `test_battle_no_client_item_proof.py` | `` |
| `test_battle_report_uses_def_before_snapshot.py` | `` |
| `test_battle_spell_gate_cooldown.py` | `gate` |
| `test_battle_v1_deterministic.py` | `` |
| `test_battle_v1_tactic_mods.py` | `` |
| `test_beta_open_flow.py` | `` |
| `test_blueprint_crafting.py` | `` |
| `test_build_costs_and_queue.py` | `` |
| `test_build_costs_enforced.py` | `` |
| `test_build_queue_busy_reject.py` | `` |
| `test_build_queue_timing.py` | `` |
| `test_buildings_d_effects.py` | `` |
| `test_buildings_effects.py` | `` |
| `test_buildings_granary_food_cap.py` | `` |
| `test_canonical_json_bytes.py` | `t0` |
| `test_capture_tile_report_written.py` | `` |
| `test_capture_tile_war_gate.py` | `gate` |
| `test_chaos_suite_smoke.py` | `smoke` |
| `test_cmd_inventory_guard.py` | `` |
| `test_command_dedupe.py` | `` |
| `test_command_submit_is_deterministic.py` | `` |
| `test_command_writer_payload_validation.py` | `` |
| `test_commands_registry_immutable.py` | `` |
| `test_constitution_snapshot_v1.py` | `determinism` |
| `test_content_registry.py` | `` |
| `test_contract_errors.py` | `contract` |
| `test_core.py` | `` |
| `test_core_lock.py` | `` |
| `test_cors_preflight_smoke.py` | `determinism, smoke, t0` |
| `test_craft_hardening.py` | `` |
| `test_criteria_artifact_written.py` | `smoke` |
| `test_criteria_scoreboard_field_increased.py` | `` |
| `test_criteria_status_field_equals.py` | `smoke` |
| `test_daily_quest_day_window.py` | `` |
| `test_dao_constitution_delay.py` | `` |
| `test_dao_governance_v1.py` | `` |
| `test_dao_guardrails.py` | `` |
| `test_dao_v1.py` | `` |
| `test_dao_world_events_law_proposals.py` | `` |
| `test_data_root_outside_repo.py` | `` |
| `test_deliverables_manifest.py` | `` |
| `test_demo_flow_script.py` | `` |
| `test_determinism.py` | `determinism, t0` |
| `test_determinism_mines_scan_smoke.py` | `determinism, smoke` |
| `test_determinism_replay_ab.py` | `determinism` |
| `test_dev_balance_writes_outside_repo.py` | `` |
| `test_done_marker_written_deterministically.py` | `smoke` |
| `test_dungeon_enter_does_not_trust_client_poi.py` | `` |
| `test_dungeon_enter_requires_poi.py` | `` |
| `test_dungeon_hardening_v1.py` | `` |
| `test_dungeon_key_faucet_v1.py` | `` |
| `test_dungeon_poi_deterministic.py` | `` |
| `test_dungeon_quick_belief_smoke_v1.py` | `belief, smoke, t1` |
| `test_dungeon_raid_accepts_breach_hold_gamble.py` | `parametrize` |
| `test_dungeon_raid_produces_report.py` | `` |
| `test_dungeon_raid_requires_key.py` | `` |
| `test_dungeon_raid_requires_squad.py` | `` |
| `test_dungeon_raid_uses_battle_engine.py` | `` |
| `test_dungeon_run_command_disabled.py` | `slow_io` |
| `test_dungeon_state_endpoint.py` | `slow_io` |
| `test_dungeon_tactic_affects_battle.py` | `` |
| `test_dungeon_tier3_requires_key.py` | `` |
| `test_dungeon_v1_flow_writes_report.py` | `` |
| `test_dungeon_v1_rewards_and_losses.py` | `` |
| `test_dungeons_recent_uses_runs_ssot.py` | `slow_io` |
| `test_dynamic_file_exists.py` | `` |
| `test_economic_cmds_require_tx_id.py` | `` |
| `test_economy_governor.py` | `` |
| `test_economy_governor_no_duplicate_override_block.py` | `` |
| `test_economy_governor_v1.py` | `` |
| `test_economy_invariants_breakers.py` | `` |
| `test_economy_sinks.py` | `` |
| `test_evidence_reasoner_v2.py` | `` |
| `test_expedition_content_integrity.py` | `` |
| `test_expedition_dd_v1.py` | `` |
| `test_expedition_determinism.py` | `determinism` |
| `test_expedition_index_and_fatigue.py` | `` |
| `test_expedition_keys_stats_v1.py` | `` |
| `test_expedition_ledger_v1.py` | `` |
| `test_expedition_run_cleanup.py` | `` |
| `test_expedition_templates_index.py` | `` |
| `test_expedition_v1.py` | `` |
| `test_expedition_v1_tick_flow.py` | `` |
| `test_faction_bonus_production.py` | `` |
| `test_factory_autopilot_required_tests_mapping.py` | `` |
| `test_failed_marker_written_deterministically.py` | `` |
| `test_fog_of_war_no_leak.py` | `` |
| `test_fog_of_war_scan_area.py` | `` |
| `test_forbidden_patterns.py` | `t0` |
| `test_frontend_served_e2e_smoke.py` | `e2e, smoke, t1` |
| `test_game_api_dedupe_smoke.py` | `api, smoke` |
| `test_game_api_expedition_smoke.py` | `api, smoke` |
| `test_game_api_initdata_required.py` | `api` |
| `test_game_api_me_alias.py` | `api` |
| `test_game_api_profile_smoke.py` | `api, smoke` |
| `test_game_api_smoke.py` | `api, smoke, t1` |
| `test_game_auto_dormant.py` | `` |
| `test_game_content_expansion.py` | `` |
| `test_game_core_locks.py` | `` |
| `test_game_dao_proposal_apply.py` | `` |
| `test_game_demo_market_alliance_e2e.py` | `e2e` |
| `test_game_dormant_no_actions.py` | `` |
| `test_game_export_audit_errors_jsonl.py` | `smoke` |
| `test_game_export_index_health.py` | `` |
| `test_game_export_index_is_deterministic.py` | `` |
| `test_game_export_lock_guard.py` | `smoke` |
| `test_game_export_no_broad_except.py` | `smoke` |
| `test_game_golden_baseline.py` | `golden` |
| `test_game_happy_path_e2e.py` | `e2e` |
| `test_game_market_mvp.py` | `` |
| `test_game_master_loop_integration.py` | `` |
| `test_game_mvp_attack_payload_compat.py` | `` |
| `test_game_mvp_command_order.py` | `` |
| `test_game_mvp_events_cursor.py` | `` |
| `test_game_mvp_idempotence_and_season_report.py` | `` |
| `test_game_mvp_tick_runner.py` | `` |
| `test_game_product_exports_v1.py` | `smoke` |
| `test_game_pve_expedition_applies_resources.py` | `` |
| `test_game_pve_expedition_deterministic.py` | `` |
| `test_game_pve_expedition_mvp.py` | `` |
| `test_game_pvp_raid_mvp.py` | `` |
| `test_game_replay_proof_v1.py` | `` |
| `test_game_ruleset_unknown_fails.py` | `` |
| `test_game_telegram_flow_contract.py` | `contract` |
| `test_game_tick.py` | `` |
| `test_gear_equip_unequip.py` | `` |
| `test_gold_freeze_snapshot.py` | `` |
| `test_hero_allocate_stats.py` | `` |
| `test_hero_b_sprint.py` | `` |
| `test_hero_v1.py` | `` |
| `test_http_deliverables_list.py` | `` |
| `test_http_idempotency_core.py` | `` |
| `test_human_flow_belief_tests_v1.py` | `belief, slow_io, t1` |
| `test_idle_penalty_decays_resources.py` | `` |
| `test_impulse_generator.py` | `` |
| `test_impulse_generator_creates_objective_when_healthy.py` | `` |
| `test_impulse_generator_policy.py` | `` |
| `test_init_workdir_reports_dir.py` | `` |
| `test_intake_idempotent.py` | `` |
| `test_intel_sharing_alliance_scan_union.py` | `` |
| `test_intel_sharing_role_gates.py` | `gate` |
| `test_intel_v1.py` | `` |
| `test_item_market_wash_trade_cap.py` | `` |
| `test_item_market_world_rules.py` | `` |
| `test_json_sort_keys_guard.py` | `` |
| `test_keys_audit_v1.py` | `` |
| `test_leaderboard_moves_after_actions.py` | `` |
| `test_ledger_corruption_fails_fast.py` | `` |
| `test_ledger_v1.py` | `` |
| `test_long_run_sim_writes_report.py` | `` |
| `test_longrun_lane_isolated.py` | `longrun, t0` |
| `test_machine_runs.py` | `` |
| `test_map_determinism.py` | `determinism` |
| `test_market_accept_idempotent_client_tx_id.py` | `` |
| `test_market_atomic_swap_happy_path.py` | `` |
| `test_market_dynamic_fees.py` | `` |
| `test_market_e_features.py` | `` |
| `test_market_invalid_offers.py` | `` |
| `test_market_journal_corruption_fail_closed.py` | `` |
| `test_market_listing_fee.py` | `` |
| `test_market_offer_expiry_unlocks.py` | `` |
| `test_market_offer_locked_meta.py` | `` |
| `test_market_offer_taken_once.py` | `` |
| `test_meta_evolution_layer.py` | `` |
| `test_metrics_keys_and_wallet.py` | `` |
| `test_mint_source_enforcement.py` | `` |
| `test_nightly_safe_dry_run.py` | `` |
| `test_no_bare_except_in_game_mvp.py` | `` |
| `test_no_broad_except_core_studio.py` | `studio` |
| `test_no_indented_imports_in_game_api_service.py` | `api` |
| `test_no_timestamps_pass.py` | `` |
| `test_no_timestamps_validator.py` | `` |
| `test_no_try_without_catch_in_ui_core.py` | `ui` |
| `test_npc_kinds_affect_outcome.py` | `` |
| `test_npc_reward_idempotent.py` | `` |
| `test_npc_tier_affects_loot_and_defense.py` | `` |
| `test_offer_locked_meta.py` | `` |
| `test_open_beta_ready_gates.py` | `gate` |
| `test_ops_json_dumps_sort_keys_guard.py` | `` |
| `test_ops_json_outputs_canonical_params.py` | `` |
| `test_ops_no_bare_except_exception.py` | `` |
| `test_ops_no_exception_handlers.py` | `` |
| `test_ops_no_silent_swallow.py` | `` |
| `test_ops_out_paths_use_write_guard.py` | `` |
| `test_ops_write_boundaries_no_repo_code_writes.py` | `` |
| `test_oracle_archive_collision_hash.py` | `smoke` |
| `test_oracle_archive_moves.py` | `` |
| `test_oracle_backlog_item_has_required_policy_fields.py` | `smoke` |
| `test_oracle_cache_hit.py` | `smoke` |
| `test_oracle_end_to_end_no_network.py` | `` |
| `test_oracle_ingest_marks_processed_zero.py` | `` |
| `test_oracle_openai_poll_cli.py` | `` |
| `test_oracle_openai_poll_cli_idempotence.py` | `` |
| `test_oracle_queue.py` | `` |
| `test_oracle_queue_meta_payload.py` | `` |
| `test_oracle_response_dedup_guard.py` | `` |
| `test_oracle_timeout_budget.py` | `smoke` |
| `test_oracle_timeout_param.py` | `smoke` |
| `test_orchestrator.py` | `` |
| `test_organism_live_cli.py` | `` |
| `test_p2e_payout_snapshot_v1.py` | `determinism` |
| `test_packaging_boot.py` | `` |
| `test_patch_bundle_apply.py` | `` |
| `test_patch_bundle_rollback.py` | `` |
| `test_patch_migrations.py` | `` |
| `test_patch_registry_smoke.py` | `smoke` |
| `test_patches.py` | `` |
| `test_phase2_1_metrics_gate.py` | `gate` |
| `test_phase2_2_replay_proof_tool.py` | `` |
| `test_phase9_invariant_gate_tool.py` | `gate` |
| `test_play_10min_sim.py` | `smoke, t1` |
| `test_play_15min_session_loop.py` | `smoke, t1` |
| `test_player_belief_error_catalog_v1.py` | `belief, t1` |
| `test_player_belief_new_player_60s.py` | `belief, slow_io, t1` |
| `test_production_building_multipliers.py` | `` |
| `test_production_from_tile.py` | `` |
| `test_proof.py` | `t0` |
| `test_proof_ignores_audit_fields.py` | `` |
| `test_proof_verify_mode.py` | `` |
| `test_public_alpha_http_flow.py` | `slow_io, t1` |
| `test_public_demo_zip_deterministic.py` | `t0` |
| `test_pve_drop_policy_ssot.py` | `` |
| `test_pvp_protected_api_guard.py` | `api, slow_io` |
| `test_pvp_reject_codes_surface.py` | `` |
| `test_pvp_replay_determinism.py` | `determinism` |
| `test_quest_rewards_idempotent.py` | `` |
| `test_region_control_deterministic.py` | `` |
| `test_region_control_v1.py` | `` |
| `test_region_tax_credits_alliance_treasury.py` | `` |
| `test_register_flow.py` | `` |
| `test_release_gate_main_world_knobs.py` | `gate` |
| `test_release_gate_smoke.py` | `gate, smoke` |
| `test_repo_hygiene.py` | `` |
| `test_reports_recent_endpoint.py` | `` |
| `test_research_branching_books.py` | `` |
| `test_research_v1.py` | `` |
| `test_risk_level_med_synonym.py` | `` |
| `test_roadmap_contains_mvp_loop_items.py` | `` |
| `test_roadmap_dependencies.py` | `` |
| `test_roadmap_seeder_idempotent.py` | `` |
| `test_roadmap_seeder_normalizes_risk_and_constraints.py` | `` |
| `test_roadmap_seeder_priority_bucket_frontier.py` | `smoke` |
| `test_roadmap_seeder_skips_failed_markers.py` | `` |
| `test_rollback_restore.py` | `` |
| `test_rubric_coverage_selfcheck.py` | `` |
| `test_runner_relpath_guard.py` | `` |
| `test_salvage_hardening.py` | `` |
| `test_salvage_v1.py` | `` |
| `test_scan_area_cooldown.py` | `` |
| `test_scan_area_creates_scan_journal.py` | `` |
| `test_scan_area_objective_progress_new_tiles_only.py` | `` |
| `test_schema_patch_requires_migration.py` | `` |
| `test_scoreboard_deterministic.py` | `` |
| `test_scout_reduces_travel_time_deterministically.py` | `` |
| `test_scout_send_report.py` | `` |
| `test_season_export_dominance.py` | `` |
| `test_season_export_includes_conquest_metrics.py` | `` |
| `test_season_export_unit_losses.py` | `` |
| `test_season_lock_v1.py` | `determinism` |
| `test_season_reset_resets_world_stats.py` | `` |
| `test_season_rewards.py` | `` |
| `test_season_rewards_claim_idempotent.py` | `` |
| `test_season_rollover.py` | `` |
| `test_season_rollover_tool_smoke.py` | `smoke` |
| `test_season_trigger_and_reset_tools.py` | `` |
| `test_season_unlock_grant.py` | `` |
| `test_season_v1.py` | `` |
| `test_season_victory_modes_dominance_and_conquest.py` | `` |
| `test_server_boot_accepts_budget_overrides.py` | `` |
| `test_server_boot_runs_one_cycle_dry_run.py` | `` |
| `test_shards_crafting_loop.py` | `` |
| `test_siege_counters_apply.py` | `` |
| `test_smoke_fast_suite.py` | `smoke` |
| `test_soulbound_book_not_tradeable.py` | `` |
| `test_spawn_occupied_blocked.py` | `` |
| `test_spell_cast_cooldown.py` | `` |
| `test_sprint_i_loop_ux.py` | `` |
| `test_sprint_j_rewards_ui.py` | `` |
| `test_stack_status_includes_blocked_tasks.py` | `` |
| `test_stack_status_includes_truth_scope_flags.py` | `` |
| `test_stack_supervisor_status_deterministic.py` | `smoke` |
| `test_start_idempotent.py` | `` |
| `test_studio_api_cli_latest_export.py` | `api, studio` |
| `test_studio_api_orders_runs_export.py` | `api, studio` |
| `test_studio_cleanup_audit_jsonl.py` | `studio` |
| `test_studio_download_endpoint.py` | `studio` |
| `test_studio_e2e.py` | `e2e, studio` |
| `test_studio_flow.py` | `studio` |
| `test_studio_http_api.py` | `studio` |
| `test_studio_http_api_post.py` | `api, studio` |
| `test_studio_intake.py` | `studio` |
| `test_studio_intake_cli_import.py` | `studio` |
| `test_studio_lock.py` | `studio` |
| `test_studio_manifest_is_deterministic.py` | `studio` |
| `test_studio_mvp_order_flow.py` | `studio` |
| `test_studio_order_validation.py` | `studio` |
| `test_studio_pipeline.py` | `studio` |
| `test_studio_readme_health.py` | `studio` |
| `test_studio_template_generator_status.py` | `studio` |
| `test_studio_templates.py` | `studio` |
| `test_studio_ui_served.py` | `studio, ui` |
| `test_studio_with_core.py` | `studio` |
| `test_studio_zip_determinism.py` | `determinism, studio` |
| `test_supervisor_budgets_delta.py` | `smoke` |
| `test_supervisor_budgets_stop_reason.py` | `smoke` |
| `test_supervisor_failed_delta_not_total.py` | `` |
| `test_supervisor_no_progress_fingerprint.py` | `smoke` |
| `test_supervisor_oracle_health_ssot.py` | `smoke` |
| `test_supervisor_oracle_timeout_stop.py` | `smoke` |
| `test_supervisor_pid_lock_windows_safe.py` | `smoke` |
| `test_supervisor_restart_backoff_cycles.py` | `smoke` |
| `test_supervisor_start_banner.py` | `smoke` |
| `test_telegram_bootstrap_player_belief_v1.py` | `belief, slow_io, smoke, t1` |
| `test_telegram_init_data_verify.py` | `` |
| `test_telegram_intents_mapping.py` | `` |
| `test_telegram_player_belief_v2_command_and_tick.py` | `belief, slow_io, smoke, t1` |
| `test_test_hygiene_guards.py` | `hygiene, t0` |
| `test_test_naming_contract.py` | `hygiene, t0` |
| `test_tick_proof_hash_deterministic.py` | `t0` |
| `test_ticker_service_calls_exporter.py` | `smoke` |
| `test_ticker_strict_mode.py` | `` |
| `test_truth_api_smoke.py` | `api, smoke` |
| `test_truth_firewall_imports.py` | `` |
| `test_truth_hash_excludes_ops_files.py` | `` |
| `test_truth_jsonl_canonical_invariant.py` | `` |
| `test_truth_schema_extended_files.py` | `` |
| `test_truth_schema_governance.py` | `` |
| `test_truth_schema_registry_completeness.py` | `` |
| `test_truth_verification_gate.py` | `gate` |
| `test_truth_write_schema_enforced.py` | `` |
| `test_tutorial_endpoint_vs1.py` | `slow_io` |
| `test_tutorial_questline_v2.py` | `` |
| `test_two_player_playtest_logic.py` | `` |
| `test_ui_browser_smoke_flow_contract.py` | `contract, smoke, ui` |
| `test_ui_browser_smoke_tool.py` | `smoke, ui` |
| `test_ui_click_surface_contract.py` | `contract, ui` |
| `test_ui_default_map_surface.py` | `ui` |
| `test_ui_double_load_guard.py` | `ui` |
| `test_ui_hud_daily_source.py` | `ui` |
| `test_ui_map_layout_contract.py` | `contract, ui` |
| `test_ui_no_inline_onclick_in_modules.py` | `ui` |
| `test_ui_onclick_handlers_global.py` | `ui` |
| `test_ui_report_autoloads_replay.py` | `ui` |
| `test_ui_runtime_smoke_tool.py` | `smoke, ui` |
| `test_ui_village_board_contract.py` | `contract, ui` |
| `test_ui_village_build_menu_contract.py` | `contract, ui` |
| `test_ui_village_scene_contract.py` | `contract, ui` |
| `test_unit_roster_extended.py` | `` |
| `test_unitgear_pipeline.py` | `` |
| `test_ux_onboarding_objectives.py` | `` |
| `test_verify_nightly_includes_phase2_1_metrics_gate.py` | `gate` |
| `test_verify_nightly_includes_phase2_1_npc_only.py` | `` |
| `test_verify_nightly_includes_phase2_2_replay_proof.py` | `` |
| `test_verify_nightly_includes_phase9_invariant_gate.py` | `gate` |
| `test_verify_runtime_proof_script.py` | `` |
| `test_vertical_slice_gating_api.py` | `slow_io` |
| `test_village_conquest_v1.py` | `` |
| `test_village_layout_v1.py` | `` |
| `test_voucher_redeem_caps.py` | `` |
| `test_wallet_balance_api.py` | `slow_io` |
| `test_war_timelines_public_export.py` | `` |
| `test_wars_f.py` | `` |
| `test_wars_f_max.py` | `` |
| `test_world_events_affect_raid.py` | `` |
| `test_world_events_calendar_v1.py` | `` |
| `test_world_events_v1.py` | `` |
| `test_world_frozen_rejects_commands.py` | `` |
| `test_world_map_poi_no_leak_when_not_scanned.py` | `` |
| `test_world_v1_gate_tool_smoke.py` | `gate, smoke` |
| `test_world_v1_vertical_slice_tool_smoke.py` | `smoke` |
