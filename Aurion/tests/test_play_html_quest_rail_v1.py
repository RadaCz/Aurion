"""play.html renders the server quest rail (v649) in the play loop board."""

from pathlib import Path

from tests.play_client_src import play_client_js

PLAY = play_client_js()


def test_play_html_renders_quest_rail():
    assert "quest_rail" in PLAY
    assert "pf.quest_rail" in PLAY
    # shows label + progress + reward + next preview
    assert "next_preview" in PLAY
    assert "Quest:" in PLAY
