"""First 15-minute human loop — REAL browser gate (clarity pass Slice 5).

Chromium walks the new-player spine end to end, clicking the same surfaces a
human would: village -> build (gold CTA click) -> active order appears ->
scout BEFORE scouts exists fail-closed with an inline reason -> build barracks
-> train scout + militia -> scout the target -> raid it -> report -> Open
target lands ON the tile -> Raid again opens the modal for the same coords and
does NOT auto-send. Console errors collected the whole run must be zero.

Ticks are deterministic via /api/game/dev/tick (no wall-clock ticker).
Screenshots are saved into the test workdir (printed on failure); the run is
the artifact — the gate must not spam the repo with binary churn.
Named with "browser": runs behind --run-ui like every Playwright gate.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server

# heavy_io: launches headless chromium against its own server; pin to the heavy_io worker so it isn't a
# third concurrent browser under `-n auto`. Otherwise a client-aborted asset fetch (WinError 10053) surfaces
# as a 500 in the console-clean assertion; it passes in zero-contention isolation.
pytestmark = [pytest.mark.gate, pytest.mark.xdist_group(name="heavy_io")]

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


def test_first_15min_browser_loop(tmp_path: Path, monkeypatch):
    if not _chromium_ready():
        pytest.skip("BROWSER NOT VERIFIED: Playwright/Chromium not available")
    from playwright.sync_api import sync_playwright
    from tools.play_html_browser_gate_v1 import _dismiss_onboard_overlay, _ensure_village_or_spawn

    monkeypatch.setenv("AURION_DEV_MODE", "1")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    shots = tmp_path / "shots"
    shots.mkdir()
    console_errors: list[str] = []

    with start_game_api_server(workdir=str(wd), web_root=str(ROOT / "aurion_web")) as (_srv, port):
        base = f"http://127.0.0.1:{port}"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.add_init_script("""() => {
              try {
                localStorage.setItem('aurion_onboard_step', 'done');
                localStorage.setItem('aurion.spotlight.done', '1');
              } catch(_e) {}
            }""")

            def tick(n: int) -> None:
                page.evaluate(f"async () => {{ await fetch('/api/game/dev/tick?n={n}', {{method:'POST'}}); await refresh(true); }}")

            # 1-2) new guest boots through the funnel; Village visible
            page.goto(f"{base}/play.html", wait_until="domcontentloaded", timeout=20000)
            _ensure_village_or_spawn(page)
            _dismiss_onboard_overlay(page)
            page.wait_for_selector('[data-testid="res-wood"]', timeout=20000)
            page.wait_for_selector('[data-testid="village-stage"], .travian-stage, .village-panel', timeout=15000)
            page.screenshot(path=str(shots / "01_village.png"))

            # 3-4) build via the ONE gold CTA; the queued build shows up in the
            #    village build-focus panel once the tick processes the command
            #    (queues are truth, not optimistic UI) — so advance one tick
            #    first. (v713 slice 6: the village scene owns its build queue;
            #    Active Orders keeps build rows only on the other scenes.)
            page.click('[data-testid="taskmaster-cta"]:not([disabled])', timeout=10000)
            tick(2)
            page.wait_for_selector('[data-testid="village-build-focus"]', timeout=15000)
            page.screenshot(path=str(shots / "02_active_order.png"))
            tick(6)

            # 5b) pre-barracks army truth (owner decision 2026-07-09): militia
            #     trains WITHOUT barracks — the button is enabled at barracks 0
            #     while scout stays disabled with an inline reason.
            page.evaluate("() => switchTab('army')")
            page.wait_for_selector('[data-testid="army-train-militia-1"]:not([disabled])', timeout=15000)
            page.wait_for_selector('[data-testid="army-train-scout-1"][disabled]', timeout=10000)
            page.wait_for_selector('[data-testid="army-lock-note-scout"]', timeout=5000)
            page.screenshot(path=str(shots / "02b_army_prebarracks.png"))

            # 6) scout BEFORE any scout exists: tile detail shows the inline
            #    fail-closed reason + a Train-scouts CTA (not a naked toast)
            page.evaluate("() => switchTab('map')")
            page.wait_for_function("() => S.map && Array.isArray(S.map.tiles) && S.map.tiles.length > 0", timeout=15000)
            page.evaluate("""() => {
              // scoutActionHtml is the PRIMARY only for unknown/fog tiles
              // (occupied tiles lead with raid) — pick a foggy one.
              const t = S.map.tiles.find(t => t && !t.occupied_by
                && (t.fog || t.unknown || String(t.type||'').toLowerCase()==='unknown'));
              if (t && typeof selectTile === 'function') selectTile(t, null, document.querySelector('.mapgrid'));
            }""")
            page.wait_for_selector('[data-testid="scout-no-scouts"]', timeout=10000)
            page.wait_for_selector('[data-testid="scout-train-cta"]', timeout=5000)
            page.screenshot(path=str(shots / "03_scout_fail_closed.png"))
            page.evaluate("() => { if (typeof closeGameModal==='function') closeGameModal(); if (typeof closeMapBottomSheet==='function') closeMapBottomSheet(); }")

            # 7) build barracks (village lab-slot path uses the same build entry)
            page.evaluate("""async () => {
              await apiPost('/api/game/quick/build?building=barracks', {});
            }""")
            tick(8)
            page.wait_for_function(
                "() => Number((((S.status||{}).village||{}).buildings||{}).barracks||0) >= 1", timeout=15000)

            # 8) train scout + militia through the army roster buttons
            page.evaluate("() => switchTab('army')")
            page.wait_for_selector('[data-testid="army-train-scout-1"]:not([disabled])', timeout=15000)
            page.click('[data-testid="army-train-scout-1"]', timeout=5000)
            # doTrain is async behind an S.busy guard — a second click while the
            # first request is in flight is silently ignored. Wait it out.
            page.wait_for_function("() => !S.busy", timeout=10000)
            page.click('[data-testid="army-train-militia-5"]', timeout=5000)
            page.wait_for_function("() => !S.busy", timeout=10000)
            tick(8)
            page.wait_for_function(
                "() => Number(((S.status||{}).troops||{}).scout||0) >= 1 && Number(((S.status||{}).troops||{}).militia||0) >= 3",
                timeout=15000)
            page.screenshot(path=str(shots / "04_army_trained.png"))

            # 9-10) scout the NPC target, then raid it (same coords the map uses)
            npc = page.evaluate("""() => {
              const v = (S.status.villages_all||[]).find(z => z && String(z.owner_id||'').startsWith('npc'));
              return v ? {x: v.x, y: v.y} : null;
            }""")
            assert npc, "seed-1 world must expose an NPC village"
            page.evaluate("""async (npc) => {
              await apiPost('/api/game/quick/scout', {x: npc.x, y: npc.y, count: 1});
            }""", npc)
            tick(6)
            page.evaluate("""async (npc) => {
              await apiPost('/api/game/quick/raid', {x: npc.x, y: npc.y, militia: 3});
            }""", npc)
            tick(8)

            # 11) reports show the battle card with same-target actions
            page.evaluate("() => switchTab('reports')")
            page.wait_for_selector('[data-testid="report-target-actions"]', timeout=15000)
            page.screenshot(path=str(shots / "05_report.png"))

            # 12) Open target lands ON the tile (selected, not just centered)
            page.click('[data-testid="report-open-target"]', timeout=5000)
            page.wait_for_function(
                "(npc) => S.tab==='map' && S.sel && Number(S.sel.x)===Number(npc.x) && Number(S.sel.y)===Number(npc.y)",
                arg=npc, timeout=15000)
            page.screenshot(path=str(shots / "06_target_selected.png"))

            # 13) Raid again: modal for the SAME coords, no auto-send
            attacks_before = _count_attacks(wd)
            page.evaluate("() => switchTab('reports')")
            page.wait_for_selector('[data-testid="report-raid-again"]', timeout=10000)
            page.click('[data-testid="report-raid-again"]', timeout=5000)
            page.wait_for_selector('[data-testid="attack-modal"]', timeout=15000)
            head = page.evaluate(
                "() => document.querySelector('[data-testid=\"attack-modal\"] .panelhead').textContent")
            assert str(npc["x"]) in head and str(npc["y"]) in head, f"modal must carry the target coords, got {head!r}"
            assert _count_attacks(wd) == attacks_before, "Raid again must not auto-send"
            page.screenshot(path=str(shots / "07_raid_again_modal.png"))
            page.click('[data-testid="attack-modal-cancel"]', timeout=5000)

            # 14) zero console errors across the whole loop
            assert not console_errors, f"console must stay clean, got: {console_errors[:5]}"

            # 15) artifacts exist
            assert len(list(shots.glob("*.png"))) >= 7, f"screenshots saved under {shots}"
            browser.close()


def _count_attacks(wd: Path) -> int:
    p = wd / "commands.jsonl"
    if not p.exists():
        return 0
    return sum(1 for line in p.read_text(encoding="utf-8").splitlines()
               if line.strip() and json.loads(line).get("type") == "ATTACK")
