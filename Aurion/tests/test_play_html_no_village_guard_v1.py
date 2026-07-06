from pathlib import Path

from tests.play_client_src import play_client_js

PLAY = play_client_js()


def test_play_html_has_no_village_guard():
    assert "function statusHasVillage()" in PLAY
    assert "function repairMissingVillage()" in PLAY
    assert "restartSessionFromUi" in PLAY
    assert "common.needVillageFirst" in PLAY


def test_play_html_does_not_render_fake_village_without_truth():
    assert "if(!statusHasVillage())" in PLAY
    assert "village.startTitle" in PLAY


def test_create_village_cta_is_real_action():
    q = (Path(__file__).resolve().parents[1] / "game" / "content" / "quests" / "tutorial_questline_v2.json").read_text(encoding="utf-8")
    assert '"action": "system:start_village"' in q
