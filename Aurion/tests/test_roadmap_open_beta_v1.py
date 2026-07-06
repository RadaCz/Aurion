"""Open beta roadmap v691 — Phases A–D UI foundations."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_phase_a_army_tab_and_replay():
    html = _read("play.html")
    assert 'data-tab="army"' in html
    assert "ui-ic-tab-army" in html
    combat = _read("js/combat.js")
    assert "detectCombatVictoryReplay" in combat
    assert "function renderArmy" in _read("js/army.js")
    css = _read("aurion-shell.css")
    assert "army-scene-full" in css


def test_phase_a_rally_hub():
    rally = _read("js/rally_hub.js")
    assert "renderRallyHubPanel" in rally
    assert "rally-hub-panel" in rally
    assert "rally-hub-panel" in _read("aurion-shell.css")


def test_phase_b_market_trade():
    market = _read("js/market.js")
    assert "doMarketCreateSuggested" in market
    assert "doMarketAccept" in market
    assert "market/create_suggested" in market or "market_create_suggested" in market


def test_phase_b_claim_and_workers():
    world = _read("js/world.js")
    assert "doClaimTile" in world
    assert "map-modal-claim" in world
    assert "CLAIM_TILE" in world
    village = _read("js/village.js")
    assert "worker-alloc-corner" in village or "renderWorkerAllocPanel" in village


def test_phase_c_signature_modules():
    assert "expedition_arc" in _read("play.html")
    assert "renderExpeditionArcBanner" in _read("js/expedition_arc.js")
    assert "detectCombatVictoryReplay" in _read("js/combat.js")


def test_phase_d_meta_hubs():
    assert "alliance_hub.js" in _read("play.html")
    assert "season_hub.js" in _read("play.html")
    assert "kingdom_hub.js" in _read("play.html")
    assert "openAllianceHubModal" in _read("js/alliance_hub.js")
    assert "openSeasonHubModal" in _read("js/season_hub.js")
    coach = _read("js/coach.js")
    assert "renderAllianceHudBtn" in coach


def test_playtest_packet_exists():
    assert (ROOT / "reports/playtests/ROADMAP_OPEN_BETA_PLAYTEST.md").is_file()


def test_version_v691():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "v708"
    assert "v708" in _read("play.html")
    assert (ROOT / "AURION_VERSION_V708.txt").is_file()
    archived = ROOT / "versions" / "archive" / "AURION_VERSION_V692.txt"
    assert archived.is_file(), "v692 snapshot should live in versions/archive"
