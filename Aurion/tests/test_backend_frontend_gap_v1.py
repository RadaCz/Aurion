"""BACKEND_FRONTEND_GAP + IMPLEMENTATION_TODO_v9 static contracts."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB

ROOT = Path(__file__).resolve().parents[1]
GAP = ROOT / "docs" / "product" / "BACKEND_FRONTEND_GAP.md"
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v9.md"
GDD = ROOT / "docs" / "product" / "GDD_ALIGNMENT.md"
SHELL = WEB / "js" / "shell.js"
RAILS = WEB / "js" / "shell_rails.js"
VILLAGE = WEB / "js" / "village.js"
WORLD = WEB / "js" / "world.js"
ARMY = WEB / "js" / "army.js"
COACH = WEB / "js" / "coach.js"
PLAY = WEB / "play.html"
CSS = WEB / "play.css"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_gap_doc_exists_with_audit_table():
    gap = _read(GAP)
    assert "Backend ↔ Frontend Gap Audit" in gap
    assert "villager_pool" in gap
    assert "target_deck" in gap
    assert "Travian parity checklist" in gap
    assert "| wired |" in gap.lower() or "**wired**" in gap


def test_todo_v9_exists_with_wire_ids():
    todo = _read(TODO)
    for wid in ("WIRE1", "WIRE4", "WIRE5", "WIRE6", "TEST1"):
        assert wid in todo


def test_wire1_deck_flow_action_payload():
    shell = _read(SHELL)
    world = _read(WORLD)
    army = _read(ARMY)
    rails = _read(RAILS)
    assert "deckFlowAction" in shell
    assert "deckActionButtonHtml" in shell
    assert "map-deck-action" in world
    assert "deck-rail-action" in rails
    assert "army-deck-action" in army
    assert "doFlowAction" in shell


def test_wire2_player_feed_activity_rail():
    rails = _read(RAILS)
    en = _read(EN)
    assert "player_feed" in rails
    assert "feed-rail-item" in rails
    assert "feedItemIcon" in _read(SHELL)
    assert "rails.activity" in en


def test_wire4_villager_pool_ui():
    village = _read(VILLAGE)
    en = _read(EN)
    cs = _read(CS)
    assert "villager_pool" in village
    assert "villager-pool-chip" in village
    assert "villager.alive" in en
    assert "villager.alive" in cs


def test_wire5_economy_pressure_banner():
    village = _read(VILLAGE)
    css = _read(CSS)
    en = _read(EN)
    assert "economy_pressure" in village
    assert "economy-pressure-banner" in village
    assert ".economy-pressure-banner" in css
    assert "economy.recommendedNext" in en


def test_wire6_world_progress_banner():
    coach = _read(COACH)
    play = _read(PLAY)
    css = _read(CSS)
    assert "renderWorldProgressBanner" in coach
    assert "world_progress" in coach
    assert "world-progress-banner" in play
    assert ".world-progress-banner" in css


def test_wire7_last_rejected_toast():
    shell = _read(SHELL)
    assert "last_rejected" in shell
    assert "notifyRejection" in shell


def test_wire8_retention_content_arc_rails():
    rails = _read(RAILS)
    assert "content-arc-rail" in rails
    assert "retention-daily-rail" in rails
    assert "content_arc" in rails
    assert "retentionSurface" in rails or "retention_surface" in rails


def test_wire9_governance_season_rails():
    rails = _read(RAILS)
    assert "gov-rail-section" in rails
    assert "governance_surface" in rails
    assert "alliance_season_surface" in rails or "allianceSeasonSurface" in rails


def test_gdd_alignment_references_gap():
    gdd = _read(GDD)
    assert "BACKEND_FRONTEND_GAP" in gdd or "v9" in gdd.lower()
