"""play.html shows world liveness (v651): a frozen world is an explicit warning, never a silent stall."""

from pathlib import Path

from tests.play_client_src import play_client_js

PLAY = play_client_js()


def test_tracks_tick_stall_and_shows_frozen_warning():
    assert "world_progress" in PLAY
    assert "S._stall" in PLAY and "S._lastTick" in PLAY
    assert "shell.worldFrozen" in PLAY
    assert "shell.worldRunning" in PLAY
