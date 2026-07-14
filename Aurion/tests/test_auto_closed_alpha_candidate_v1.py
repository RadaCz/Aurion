from __future__ import annotations

from pathlib import Path

import pytest

from tools.auto_closed_alpha_candidate_v1 import Step, build_doc, check_protected_files_not_larger, phase_names, protected_file_baseline, run_phase, verdict_from_steps


def test_auto_closed_alpha_verdict_logic_v1() -> None:
    assert verdict_from_steps([{"ok": True}, {"ok": True}]) == "AUTO_CLOSED_ALPHA_CANDIDATE_PASS"
    assert verdict_from_steps([{"ok": True}, {"ok": False}]) == "AUTO_CLOSED_ALPHA_CANDIDATE_FAIL"


def test_auto_closed_alpha_doc_contract_v1() -> None:
    doc = build_doc(
        [Step("compileall", True, "ok"), Step("first_session_autoplayer", True, "FIRST_SESSION_PLAYABLE")],
        protected_baseline={"clients/game_api/service.py": {"bytes": 1, "sha256": "x"}},
    )
    assert doc["schema"] == "auto_closed_alpha_candidate_v1"
    assert doc["verdict"] == "AUTO_CLOSED_ALPHA_CANDIDATE_PASS"
    assert doc["failed_steps"] == []
    assert len(doc["steps"]) == 2


def test_auto_closed_alpha_protected_file_baseline_current_v1() -> None:
    root = Path(__file__).resolve().parents[1]
    baseline = protected_file_baseline()
    assert baseline["clients/game_api/service.py"]["exists"] is True
    assert baseline["game/mvp/tick_runner.py"]["exists"] is True
    assert baseline["clients/game_api/service.py"]["bytes"] == (root / "clients" / "game_api" / "service.py").stat().st_size
    assert baseline["game/mvp/tick_runner.py"]["bytes"] == (root / "game" / "mvp" / "tick_runner.py").stat().st_size
    step = check_protected_files_not_larger(baseline)
    assert step.ok is True


def test_auto_closed_alpha_phase_names_include_resume_lane_v1() -> None:
    names = phase_names()
    for name in ("compileall", "t0", "t1", "closed_alpha", "opus", "first_session", "ui_contract", "copy_audit", "second_loop", "progression_30min", "report_replay", "report_journal_ui", "synthetic_player",
        "one_more_click", "confused_player", "boredom_proxy", "first_screen_reward", "browser_console", "ui_stage_shell", "public_game_prefix_assets", "ui_scene_director", "ui_scene_polish", "ui_runtime_flow_p1_repair", "ui_runtime_flow_v34_repair", "ui_runtime_console_p1_repair", "ui_runtime_flow", "first_day_guide", "human_backlog", "status_manifest", "protected", "all"):
        assert name in names


def test_auto_closed_alpha_protected_phase_is_bounded_v1() -> None:
    step = run_phase("protected")
    assert step.name == "protected_files_not_larger"
    assert step.ok is True


def test_auto_closed_alpha_synthetic_player_phase_is_bounded_v1() -> None:
    step = run_phase("synthetic_player", timeout=120)
    assert step.name == "synthetic_player_lab"
    assert step.ok is True


def test_auto_closed_alpha_one_more_click_phase_is_bounded_v1() -> None:
    step = run_phase("one_more_click", timeout=180)
    assert step.name == "one_more_click_bot"
    assert step.ok is True

def test_auto_closed_alpha_confused_player_phase_is_bounded_v1() -> None:
    step = run_phase("confused_player", timeout=120)
    assert step.name == "confused_player_bot"
    assert step.ok is True


# Round 10 R10-4: this phase spawns a subprocess-driven bot that hits the
# game HTTP loop hard; under -n auto with 8+ workers concurrently spawning
# their own dev servers the bot's internal round-trip hits its TimeoutError.
# Solo it passes reliably (proven in Round 9 R9-5 investigation). Serializing
# with the same heavy_io group curl_smoke uses removes the parallel-load
# contention without touching bot internals.
@pytest.mark.xdist_group(name="heavy_io")
def test_auto_closed_alpha_boredom_proxy_phase_is_bounded_v1() -> None:
    step = run_phase("boredom_proxy", timeout=180)
    assert step.name == "boredom_proxy_bot"
    assert step.ok is True


def test_auto_closed_alpha_first_screen_reward_phase_is_bounded_v1() -> None:
    step = run_phase("first_screen_reward", timeout=120)
    assert step.name == "first_screen_reward_visibility"
    assert step.ok is True



def test_auto_closed_alpha_browser_console_phase_is_bounded_v1() -> None:
    step = run_phase("browser_console", timeout=120)
    assert step.name == "browser_console_p1_hardening"
    assert step.ok is True


def test_auto_closed_alpha_ui_stage_shell_phase_is_bounded_v1() -> None:
    step = run_phase("ui_stage_shell", timeout=120)
    assert step.name == "ui_stage_shell_gate"
    assert step.ok is True


def test_auto_closed_alpha_public_game_prefix_assets_phase_is_bounded_v1() -> None:
    step = run_phase("public_game_prefix_assets", timeout=120)
    assert step.name == "public_game_prefix_asset_gate"
    assert step.ok is True


def test_auto_closed_alpha_ui_scene_director_phase_is_bounded_v1() -> None:
    step = run_phase("ui_scene_director", timeout=120)
    assert step.name == "ui_scene_director_gate"
    assert step.ok is True


def test_auto_closed_alpha_ui_scene_polish_phase_is_bounded_v1() -> None:
    step = run_phase("ui_scene_polish", timeout=120)
    assert step.name == "ui_scene_polish_gate"
    assert step.ok is True


def test_auto_closed_alpha_ui_runtime_flow_phase_is_declared_v1() -> None:
    names = phase_names()
    assert "ui_runtime_flow" in names



def test_auto_closed_alpha_ui_runtime_flow_p1_repair_phase_is_declared_v1() -> None:
    from tools.auto_closed_alpha_candidate_v1 import phase_names

    assert "ui_runtime_flow_p1_repair" in phase_names()


def test_auto_closed_alpha_ui_runtime_flow_v34_repair_phase_is_declared_v1() -> None:
    from tools.auto_closed_alpha_candidate_v1 import phase_names

    assert "ui_runtime_flow_v34_repair" in phase_names()


def test_auto_closed_alpha_ui_runtime_console_p1_repair_phase_is_declared_v1() -> None:
    assert "ui_runtime_console_p1_repair" in phase_names()
    step = run_phase("ui_runtime_console_p1_repair", timeout=120)
    assert step.name == "ui_runtime_console_p1_repair_gate"
    assert step.ok, step.detail


def test_auto_closed_alpha_first_day_guide_phase_is_bounded_v1() -> None:
    assert "first_day_guide" in phase_names()
    step = run_phase("first_day_guide", timeout=120)
    assert step.name == "first_day_guide_gate"
    assert step.ok, step.detail
