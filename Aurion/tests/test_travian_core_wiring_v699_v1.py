"""TRAVIAN_CORE_WIRING_PASS — static wiring smoke for v693-v699 core UX."""

from pathlib import Path

from tests.play_client_src import play_client_js

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"
PLAY = play_client_js()


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_travian_core_wiring_pass():
    assert 'data-tab="village"' in PLAY
    assert "taskmaster-dock" in PLAY
    assert "build-queue-dock" in _read("js/build_queue_dock.js")
    assert "build-queue-cta" not in _read("js/build_queue_dock.js")
    assert "travian-fields-cards-only" not in _read("js/village.js")
    assert "isoRing-fields" in _read("js/village.js")
    assert "renderArmyLocked" in _read("js/army.js")
    assert "label_key" in (ROOT / "game" / "mvp" / "player_feed_v1.py").read_text(encoding="utf-8")
    assert "action_preview_v1" in (ROOT / "game" / "mvp" / "player_flow_actions_v1.py").read_text(encoding="utf-8")
    assert "map-tile-footer" in _read("js/world.js")
    assert "market-starter-card" in _read("js/market.js")
    assert "shouldShowNextActionChip" in _read("js/next_action_chip.js")
