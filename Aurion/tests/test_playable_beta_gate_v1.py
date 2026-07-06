"""Playable beta gate — static contracts for P1–P7 (PLAYABLE_BETA_GATE.md)."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from tests.play_client_src import WEB, play_client_bundle

ROOT = Path(__file__).resolve().parents[1]
GATE_DOC = ROOT / "docs" / "product" / "PLAYABLE_BETA_GATE.md"
GIVE_DOC = ROOT / "reports" / "playtests" / "GIVE_TO_FRIENDS.md"
PLAY_HTML = WEB / "play.html"
ONBOARD_HTML = WEB / "onboard.html"
LAUNCHER = ROOT / "tools" / "play_launcher_v1.py"
ONBOARD = WEB / "js" / "onboard_play.js"
VILLAGE = WEB / "js" / "village.js"
WORLD = WEB / "js" / "world.js"
QUESTS = WEB / "js" / "quests.js"
CSS = WEB / "play.css"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_p7_gate_and_tester_docs_exist():
    assert GATE_DOC.is_file()
    body = _read(GATE_DOC)
    assert "P1" in body and "P7" in body
    assert GIVE_DOC.is_file()
    give = _read(GIVE_DOC)
    assert "play.html?onboard=1" in give
    assert "15-minute" in give.lower() or "15 min" in give.lower()


def test_p1_launcher_opens_onboard_play_url():
    src = _read(LAUNCHER)
    assert "play.html?onboard=1" in src


def test_p1_play_html_boot_chain():
    html = _read(PLAY_HTML)
    assert "play.css" in html
    assert "session_guest_stub.js" in html
    assert "js/app.js" in html
    assert 'data-tab="village"' in html


def test_p2_spotlight_tour_wiring():
    html = _read(PLAY_HTML)
    onboard = _read(ONBOARD)
    bundle = play_client_bundle()
    assert "onboard_play.js" in html
    assert "renderOnboardPlay" in onboard
    assert "onboardOverlay" in html or "onboard-overlay" in html
    assert 'data-testid="onboard-skip"' in onboard
    assert 'data-testid="onboard-next"' in onboard
    assert "ONBOARD_STEP_KEY" in onboard
    assert "onboard.step1" in _read(EN)
    assert "onboard.step1" in _read(CS)
    assert ".onboard-overlay" in _read(CSS)
    assert "renderOnboardPlay" in bundle


def test_p2_onboard_portal_links_play():
    onboard = _read(ONBOARD_HTML)
    assert 'href="/play.html?onboard=1"' in onboard


def test_p3_golden_loop_surface_commands():
    bundle = play_client_bundle()
    assert "doBuild" in bundle
    assert "doTrain" in bundle or "doTrainUnit" in bundle
    assert "doScout" in bundle
    assert "claimQuest" in _read(QUESTS)
    assert "attention-primary-cta" in bundle


def test_p4_village_game_feel_not_wireframe():
    village = _read(VILLAGE)
    css = _read(CSS)
    assert "landscape-backdrop" in village
    assert "field-art" in village
    assert "fieldIllustrationSvg" in village
    assert ".landscape-backdrop" in css
    assert ".field-art" in css


def test_p5_map_coords_and_scout():
    world = _read(WORLD)
    css = _read(CSS)
    assert "formatMapCoords" in world
    assert "doScout" in world or "doScout" in play_client_bundle()
    assert "map-minimap" in world or "mapgrid-iso" in world
    assert "tile-coord" in world or "map-tile-coord" in world


def test_p6_no_silent_reject_path():
    bundle = play_client_bundle()
    assert "notifyRejection" in bundle
    assert "apiPostConfirm" in bundle
    assert "toast(" in bundle


def test_layout_collapsible_rails():
    html = _read(PLAY_HTML)
    css = _read(CSS)
    rails = _read(WEB / "js" / "shell_rails.js")
    assert 'data-testid="rail-toggle-queue"' in html
    assert 'data-testid="rail-toggle-inspector"' in html
    assert "rail-collapsed" in css
    assert "initRailPanelToggles" in rails


def _unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_p1_optional_live_health_and_beta_start():
    """Skipped unless stack already running on :8080."""
    import http.client

    port = 8080
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
        conn.request("GET", "/api/health")
        resp = conn.getresponse()
        if resp.status != 200:
            pytest.skip("no healthy stack on :8080")
        conn.close()
    except OSError:
        pytest.skip("no stack on :8080")

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20.0)
    try:
        conn.request("POST", "/api/game/beta/start", body=b"{}", headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        body = resp.read(8192)
        assert resp.status == 200
        doc = json.loads(body.decode("utf-8"))
        assert doc.get("ok") is True
        assert doc.get("player_id")
    finally:
        conn.close()
