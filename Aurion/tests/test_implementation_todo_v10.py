"""IMPLEMENTATION_TODO_v10 — re-export vertical slice combat contracts."""

from tests.test_vertical_slice_combat_v1 import (  # noqa: F401
    test_app_intercepts_raid_flow_actions,
    test_combat_i18n_en_keys,
    test_combat_js_references_tactic_id_and_replay,
    test_play_html_loads_combat_js,
    test_quick_raid_passes_attacker_tactic,
    test_reports_js_has_replay_hook,
    test_tactics_v1_json_exists_and_has_attack_defense_tags,
    test_v10_docs_linked,
    test_world_js_delegates_attack_to_modal,
)
