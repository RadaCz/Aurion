"""play.html must be DRIVEN by server player_flow (v646), not stitch the loop from guesses.

Static source checks: the Play Loop Board reads status.player_flow, renders the current goal, the
server-recommended action (executed verbatim via doFlowAction), the latest result, and never hides a
server-provided disabled reason.
"""

from pathlib import Path

from tests.play_client_src import play_client_js

PLAY = play_client_js()


def test_reads_player_flow():
    assert "player_flow" in PLAY
    assert "renderFlowBoard" in PLAY and "doFlowAction" in PLAY


def test_renders_goal_and_action_and_results():
    assert "current_goal" in PLAY
    assert "available_actions" in PLAY
    assert "latest_results" in PLAY


def test_executes_server_action_verbatim():
    # The recommended button calls the server-described api with its query + payload (no invention).
    assert "a.api" in PLAY and "a.query" in PLAY and "a.payload" in PLAY


def test_does_not_hide_disabled_reason():
    # When the server marks an action disabled with a reason, the UI shows it.
    assert "primary.reason" in PLAY


def test_flow_board_wired_into_refresh():
    assert "renderFlowBoard();" in PLAY
    assert 'id="flowboard"' in PLAY


def test_session_flow_rail_and_phase_ui():
    assert 'id="flowRail"' in PLAY
    assert "renderFlowRail" in PLAY
    assert "session_moment" in PLAY
    assert "sessionMoment" in PLAY
    assert "sortDeckForSession" in PLAY
    assert "ui-action-first" in PLAY
    assert "flow-step" in PLAY
