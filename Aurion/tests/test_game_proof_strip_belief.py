import pathlib


def _read(rel: str) -> str:
    p = pathlib.Path(__file__).resolve().parents[1] / rel
    return p.read_text(encoding='utf-8', errors='strict')


def test_proof_strip_card_exists_in_html() -> None:
    html = _read('clients/game_api/web_ui/index.html')
    assert 'proofStripCard' in html
    assert '/api/game/reports/recent?limit=1' in html
    assert 'aurion.ui.last_report_id.v1' in html
    # v188: momentum history anchors
    assert 'aurion.ui.proof_history.v1' in html
    # v189: proof cache key (offline/budget continuity)
    assert 'aurion.ui.proof_cache.v1' in html
    # v190: loop glue keys + loop meta anchor
    assert 'aurion.ui.last_action.v1' in html
    assert 'aurion.ui.pending_action.v1' in html
    assert 'proofStripLoopMeta' in html
    assert 'proofStripMomentumMeta' in html
    assert 'proofStripMomentumBody' in html
    assert 'proofStripNextMeta' in html
    assert 'proofStripNextBtns' in html
    assert 'proofStripRewardMeta' in html
    assert 'proofStripHighlights' in html
    assert 'proofStripRewardBody' in html
    # v191: replay readiness badge + hotkey bridge
    assert 'proofStripReplayMeta' in html
    assert 'aurion.ui.last_replay_ready.v1' in html


def test_proof_strip_script_is_included() -> None:
    html = _read('clients/game_api/web_ui/index.html')
    assert 'ui/modules/ui_proof_strip.js' in html
    # v191: hotkeys module for replay (press R)
    assert 'ui/modules/ui_hotkeys.js' in html
    # v191: hotkeys module is included for replay open
    assert 'ui/modules/ui_hotkeys.js' in html


def test_proof_strip_is_wired_in_refresh_pipeline() -> None:
    core = _read('clients/game_api/web_ui/ui/ui_core_impl.js')
    assert '__ui_proof_strip_refresh' in core

    tabs = _read('clients/game_api/web_ui/ui/ui_tabs_impl.js')
    assert 'move("proofStripCard", sideSlot)' in tabs


def test_proof_strip_next_step_actions_are_present() -> None:
    mod = _read('clients/game_api/web_ui/ui/modules/ui_proof_strip.js')
    assert 'map:attack:npc:safe' in mod
    assert 'dungeon:raid:safe' in mod
    assert 'map:scan:8' in mod
    assert '/api/game/reports/' in mod
    assert 'Highlights:' in mod
    # v188: momentum key
    assert 'aurion.ui.proof_history.v1' in mod
    # v189: proof cache key + cached fallback marker
    assert 'aurion.ui.proof_cache.v1' in mod
    assert 'Cached' in mod
    # v190: loop glue keys
    assert 'aurion.ui.last_action.v1' in mod
    assert 'aurion.ui.pending_action.v1' in mod
    # v191: replay-ready storage key + badge text
    assert 'aurion.ui.last_replay_ready.v1' in mod
    assert 'press R' in mod
    # v191: replay readiness key
    assert 'aurion.ui.last_replay_ready.v1' in mod
