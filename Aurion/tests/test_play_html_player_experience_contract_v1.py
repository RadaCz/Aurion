"""play.html player experience static contracts (presentation, retention, social, mid-game)."""

from pathlib import Path

from tests.play_client_src import play_client_bundle

PLAY = play_client_bundle()


def test_pe_situation_hero_panel():
    assert 'id="situationPanel"' in PLAY
    assert "situation-hero" in PLAY
    assert "situation-badge" in PLAY and "phaseBadge" in PLAY
    assert "situation-headline" in PLAY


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


def test_pe_retention_strip_markup():
    assert 'id="retentionStrip"' in PLAY
    assert "retention-strip" in PLAY and "retention-card" in PLAY
    assert "renderRetentionSurface" in PLAY


def test_pe_daily_claim_wired():
    assert "claimDailyReward" in PLAY
    assert "/api/game/daily/claim" in PLAY


def test_pe_session_summary_modal():
    assert 'id="sessionSummaryModal"' in PLAY
    assert "showSessionSummary" in PLAY
    assert "resetInactivityTimer" in PLAY
    assert "INACTIVITY_MS" in PLAY


def test_pe_social_strip():
    assert 'id="socialStrip"' in PLAY
    assert "renderSocialSurface" in PLAY
    assert "social_surface" in PLAY


def test_pe_content_arc_badge():
    assert 'id="actBadge"' in PLAY
    assert "renderContentArc" in PLAY
    assert "content_arc" in PLAY


def test_pe_coach_collapsed_when_flow_leads():
    assert "collapsed-by-flow" in PLAY


def test_pe_midgame_strip():
    assert 'id="midgameStrip"' in PLAY
    assert "midgame-strip" in PLAY and "midgame-chip" in PLAY
    assert "renderMidgameSurface" in PLAY and "midgameFlowAction" in PLAY
    assert "midgame_surface" in PLAY
    assert "midgame-pinned" in PLAY


def test_pe_season_alliance_strip():
    assert 'id="seasonStrip"' in PLAY
    assert "season-strip" in PLAY and "renderSeasonAllianceSurface" in PLAY
    assert "alliance_season_surface" in PLAY
    assert "joinAllianceFromStrip" in PLAY


def test_pe_governance_strip_sprint_h():
    assert 'id="govStrip"' in PLAY
    assert 'id="daoVoteModal"' in PLAY
    assert "gov-strip" in PLAY and "renderGovernanceSurface" in PLAY
    assert "governance_surface" in PLAY
    assert "openGovChip" in PLAY
    assert "castDaoVote" in PLAY
    assert "showDaoVoteModal" in PLAY
    assert "season_buff_vote" in PLAY


def test_pe_juice_pass_sprint_f():
    assert "victory-pop" in PLAY and "loot-fly" in PLAY
    assert "scout-reveal" in PLAY and "target-flip" in PLAY
    assert "playGameSfx" in PLAY
    assert "disabled — no audio" in PLAY or "playSfx(_kind)" in PLAY
