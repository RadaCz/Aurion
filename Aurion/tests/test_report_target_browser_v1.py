"""Report same-target actions — REAL browser interaction proof (VS1 closure Slice 4).

test_report_same_target_actions_v1 locks the static contracts and the feed
target coords; this drives the actual buttons in Chromium:

  raid npc(5,0) -> defeat report -> [Open target on map] switches + centers the
  map on (5,0) -> [Raid again] opens the attack modal for the SAME coords and
  does NOT auto-send (command queue unchanged while the modal is open).

Named with "browser" on purpose: conftest keeps Playwright tests behind
--run-ui, exactly like the other browser gates.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server

pytestmark = [pytest.mark.gate]

ROOT = Path(__file__).resolve().parents[1]


def _chromium_ready() -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return False
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            b.close()
        return True
    except Exception:
        return False


def test_report_same_target_buttons_drive_the_loop(tmp_path: Path, monkeypatch):
    if not _chromium_ready():
        pytest.skip("Playwright/Chromium not available")
    from playwright.sync_api import sync_playwright
    from tools.play_html_browser_gate_v1 import _dismiss_onboard_overlay, _ensure_village_or_spawn

    monkeypatch.setenv("AURION_DEV_MODE", "1")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)

    with start_game_api_server(workdir=str(wd), web_root=str(ROOT / "aurion_web")) as (_srv, port):
        base = f"http://127.0.0.1:{port}"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            page.add_init_script("""() => {
              try {
                localStorage.setItem('aurion_onboard_step', 'done');
                localStorage.setItem('aurion.spotlight.done', '1');
              } catch(_e) {}
            }""")
            page.goto(f"{base}/play.html", wait_until="domcontentloaded", timeout=20000)
            _ensure_village_or_spawn(page)
            _dismiss_onboard_overlay(page)
            page.wait_for_selector('[data-testid="res-wood"]', timeout=20000)

            # Drive the loop through the SAME api the buttons use; ticks via dev/tick.
            page.evaluate("""async () => {
              await apiPost("/api/game/quick/train?unit=militia&n=3", {});
              await fetch("/api/game/dev/tick?n=8", {method:"POST"});
              await refresh(true);
            }""")
            page.wait_for_function(
                "() => Number(((S.status||{}).troops||{}).militia||0) >= 3", timeout=15000)
            page.evaluate("""async () => {
              await apiPost("/api/game/quick/raid", {x: 5, y: 0, militia: 3});
              await fetch("/api/game/dev/tick?n=8", {method:"POST"});
              await refresh(true);
            }""")

            # Battle report card renders the same-target row bound to (5,0).
            page.evaluate("() => switchTab('reports')")
            page.wait_for_selector('[data-testid="report-target-actions"]', timeout=15000)
            coords = page.evaluate("""() => {
              const b = document.querySelector('[data-testid="report-open-target"]');
              return b ? {x: b.dataset.rtX, y: b.dataset.rtY} : null;
            }""")
            assert coords == {"x": "5", "y": "0"}, f"target row must bind the report coords, got {coords}"

            # 1) Open target on map -> map tab + centered AND the target tile
            #    selected (its context panel opens - the player lands ON the decision).
            page.click('[data-testid="report-open-target"]', timeout=5000)
            page.wait_for_function(
                "() => S.tab === 'map' && S.mapCenter && Number(S.mapCenter.x) === 5 && Number(S.mapCenter.y) === 0",
                timeout=10000)
            page.wait_for_function(
                "() => S.sel && Number(S.sel.x) === 5 && Number(S.sel.y) === 0",
                timeout=10000)

            # 2) Raid again -> attack modal for the SAME coords, and NO auto-send.
            cmds_before = _count_attacks(wd)
            page.evaluate("() => switchTab('reports')")
            page.wait_for_selector('[data-testid="report-raid-again"]', timeout=10000)
            page.click('[data-testid="report-raid-again"]', timeout=5000)
            page.wait_for_selector('[data-testid="attack-modal"]', timeout=15000)
            head = page.evaluate(
                "() => document.querySelector('[data-testid=\"attack-modal\"] .panelhead').textContent")
            assert "5" in head and "0" in head, f"attack modal must show the same target coords, got {head!r}"
            assert _count_attacks(wd) == cmds_before, "Raid again must NOT auto-send the raid"

            # closing the modal leaves the app alive (no console wreckage)
            page.click('[data-testid="attack-modal-cancel"]', timeout=5000)
            browser.close()


def _count_attacks(wd: Path) -> int:
    p = wd / "commands.jsonl"
    if not p.exists():
        return 0
    return sum(1 for line in p.read_text(encoding="utf-8").splitlines()
               if line.strip() and json.loads(line).get("type") == "ATTACK")
