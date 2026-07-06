"""play.html renders the server target deck + scout intel (v647/v648) — Map is strategy, not pixels."""

from tests.play_client_src import play_client_js

PLAY = play_client_js()


def test_renders_target_deck_from_server():
    assert "target_deck" in PLAY
    assert "army.targetsHint" in PLAY
    assert "doFlowAction(" in PLAY and "t.action.api" in PLAY


def test_renders_scout_intel_in_feed():
    assert "it.intel" in PLAY
    assert "recommended_troops" in PLAY and "possible_loot" in PLAY
    assert "target_flavor" in PLAY or "combat_outcome" in PLAY


def test_renders_safe_full_greedy_raid_choices():
    assert "army.safeRaid" in PLAY and "army.fullRaid" in PLAY and "army.greedyRaid" in PLAY
    assert "renderRaidChoiceButtons" in PLAY
    assert "army.targetsTitle" in PLAY
