"""play.html player experience static contracts (presentation, victory, tempo, juice).

UI-diet Slice A removed the dead legacy strips (retention / social / act-badge / midgame /
season / governance / situation) — they were hidden (`display:none`, behind `S.useLegacyStrips`)
and rendered only into now-deleted panels, so their markup contracts went with them. The live
surfaces (target hunt cards, victory moment, session summary, tempo, juice) are still guarded.
"""

from pathlib import Path

from tests.play_client_src import play_client_bundle

PLAY = play_client_bundle()


def test_pe_three_target_hunt_cards():
    assert "target-cards" in PLAY and "target-card" in PLAY
    assert "renderTargetHuntCards" in PLAY and "buildTargetCard" in PLAY
    assert "sortDeckForSession(deck).slice(0,3)" in PLAY
    assert "army.targetsTitle" in PLAY or "Targets nearby" in PLAY


def test_pe_victory_moment_overlay():
    assert 'id="victoryMoment"' in PLAY
    assert "victory-overlay" in PLAY and "victory-card" in PLAY
    assert "checkVictoryMoment" in PLAY
    assert "combat_outcome" in PLAY and "dismissVictory" in PLAY


def test_pe_raid_first_session_tempo():
    assert "isEarlyActionPhase" in PLAY and "hasCompletedRaid" in PLAY
    assert "tempo-action-first" in PLAY
    assert "flow.scout" in PLAY or "map.scoutBtn" in PLAY or "Scout" in PLAY
    assert "applySessionTempo" in PLAY


def test_pe_daily_claim_wired():
    assert "claimDailyReward" in PLAY
    assert "/api/game/daily/claim" in PLAY


def test_pe_session_summary_modal():
    assert 'id="sessionSummaryModal"' in PLAY
    assert "showSessionSummary" in PLAY
    assert "resetInactivityTimer" in PLAY
    assert "INACTIVITY_MS" in PLAY


def test_pe_coach_collapsed_when_flow_leads():
    assert "collapsed-by-flow" in PLAY


def test_pe_juice_pass_sprint_f():
    assert "victory-pop" in PLAY and "loot-fly" in PLAY
    assert "scout-reveal" in PLAY and "target-flip" in PLAY
    assert "playGameSfx" in PLAY
    assert "disabled — no audio" in PLAY or "playSfx(_kind)" in PLAY
