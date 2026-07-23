"""Canonical play.html first-session contract (v663 Phase C).

UI-diet Slice A removed the dead first-session panels (flowboard / first10MinPlan /
playerFirstRewardPanel / nextStepPanel — hidden legacy strips). The first-session BEHAVIOUR
(the player_flow board, plan/reward/next-hint helpers) is still guarded via its JS symbols.
"""

from tests.play_client_src import play_client_js

PLAY = play_client_js()


def test_flowboard_is_primary_cta_surface():
    assert "renderFlowBoard" in PLAY and "doFlowAction" in PLAY
    assert "current_goal" in PLAY and "available_actions" in PLAY


def test_auto_start_without_dev_tools_dominance():
    assert "/api/game/beta/start" in PLAY
    assert "Developer tools" not in PLAY
    assert "RESET WORLD" not in PLAY


def test_first_ten_minutes_plan():
    assert "firstSession.plan.title" in PLAY or "firstSession.plan.phase" in PLAY
    assert all(x in PLAY for x in ("firstSession.step.village", "firstSession.step.farm", "firstSession.step.map"))


def test_reward_panel_and_helpers():
    assert "function betaPlayerSetReward" in PLAY
    assert "betaPlayerFirstGoalStarted" in PLAY


def test_claim_reward_secondary_button():
    assert 'a.id==="claim_reward"' in PLAY


def test_next_step_panel():
    assert "next_hint" in PLAY


def test_coach_defers_to_flowboard():
    assert "flowPrimary" in PLAY
    assert "firstSession.continueGold" in PLAY or "coach.flowHint" in PLAY
