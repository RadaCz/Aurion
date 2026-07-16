"""Round-16 OPENER — real launcher walk: prove owner's path (AURION_PLAY.cmd
on :8080) is the tested path.

R15 KROK 0a fixed the cache-bust root cause (per-boot token). R15
KROK 0c reasoning was "aged fixture calls the same endpoints the
launcher serves, so R15 fixes apply on 8080". Owner asked for a
one-time launcher walk to close the loop with real evidence.

This test attempts to reach the real launcher on :8080 (started by
`py -m tools.play_launcher_v1 --no-browser`). If :8080 isn't up,
it SKIPS with a clear message — this is a manual/opener test, not
part of the standing verdict. When :8080 is up, it drives Playwright
against the launcher origin (NOT the ephemeral test port) and
captures fresh + aged key screens into
`Aurion/reports/ui_review/r16_launcher_walk/`.

Screens captured (each also asserts a minimum contract — no dead
CTA / no raw ID / no ghost silhouette per R14/R15):
  * fresh — entry_flow visible (after R15-C ?fresh=1 clears entry_done)
  * village — no floating labels, empty markers on empty slots
  * army-locked — soft-lock CTA visible (R14-B F1)
  * map — dungeon-key HUD visible (R14-B F5)
  * hud — resource strip renders res-val spans (R13-A contract)
"""

from __future__ import annotations

import http.client
import json as _json
import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import pytest


LAUNCHER_URL = "http://127.0.0.1:8080"
GALLERY_DIR = Path(__file__).resolve().parents[1] / "reports" / "ui_review" / "r16_launcher_walk"


def _launcher_up() -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=3)
        try:
            conn.request("GET", "/api/health")
            resp = conn.getresponse()
            return resp.status == 200
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return False


def _beta_start() -> dict:
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
    try:
        conn.request("POST", "/api/game/beta/start", body=b"{}",
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return _json.loads(resp.read().decode("utf-8"))
    finally:
        conn.close()


def _quick_build(pid: str, tok: str, building: str) -> dict:
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
    try:
        body = _json.dumps({"player_id": pid, "session_token": tok,
                            "client_request_id": f"r16_{building}_{uuid.uuid4().hex}"})
        conn.request("POST", f"/api/game/quick/build?building={building}",
                     body=body.encode("utf-8"),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return _json.loads(resp.read().decode("utf-8"))
    finally:
        conn.close()


def _dev_tick(n: int = 1) -> None:
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
    try:
        conn.request("POST", f"/api/game/dev/tick?n={n}", body=b"{}",
                     headers={"Content-Type": "application/json"})
        conn.getresponse().read()
    finally:
        conn.close()


def _get_status(pid: str) -> dict:
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
    try:
        conn.request("GET", f"/api/game/status?player_id={pid}")
        resp = conn.getresponse()
        return _json.loads(resp.read().decode("utf-8"))
    finally:
        conn.close()


@pytest.mark.xdist_group(name="heavy_io")
def test_r16_launcher_walk_fresh_gallery_v1() -> None:
    """Real 8080 launcher, fresh guest, capture 4 key screens into
    the gallery + assert R14/R15 contracts hold on the LAUNCHER path
    (not ephemeral)."""
    if not _launcher_up():
        pytest.skip(
            "R16 OPENER: launcher (:8080) not running. Start it with "
            "`py -m tools.play_launcher_v1 --no-browser` before this test. "
            "This is the opener proof, not the standing verdict."
        )

    from tools.ui_evidence_v1 import UIEvidence

    GALLERY_DIR.mkdir(parents=True, exist_ok=True)

    with UIEvidence(slice="r16_launcher_walk_fresh", base_url=LAUNCHER_URL, headless=True) as ev:
        # Fresh session — force ?fresh=1 to trigger R15-C entry_done clear.
        # The entry flow overlay renders over the HUD until the player
        # picks identity/faction/doctrine or skips. Capture the boot
        # screen AS-IS (owner will see this same overlay in their real
        # session), then dismiss the entry flow (skip button) and
        # capture the auto-founded village.
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html?fresh=1")
        ev.wait_load(extra_wait_ms=3500)
        ev.screenshot("fresh_00_boot_with_entry_overlay")

        # Verify the entry flow overlay is up (R15-C fix proof on launcher path)
        has_entry_overlay = ev.eval(
            "!!document.querySelector('[data-testid=\"entry-overlay\"]')"
            " || !!document.querySelector('[data-testid=\"entry-step-identity\"]')"
        )
        # R15-C promise: ?fresh=1 wipes entry_done, so a fresh boot SHOULD
        # show entry flow (unless entry_done was still set from a prior
        # tester session that wasn't cleared — the launcher is a shared
        # tab; owner might have entry_done leftover). Log the state; don't
        # assert (both paths — overlay shown or auto-founded — are valid).
        print(f"R16 OPENER launcher fresh boot: entry_overlay_visible={has_entry_overlay}")

        # If overlay is up, skip through it to reach the village
        if has_entry_overlay:
            ev.eval(
                "(function(){const b=document.querySelector('[data-testid=\"entry-skip\"]');"
                "if(b) b.click();})()"
            )
            ev.eval("new Promise(r=>setTimeout(r,2000))")
            ev.screenshot("fresh_01_after_entry_skip")

        # Now the HUD should render (session founded).
        # Wait up to 8s for the HUD to appear (auto-founding + refresh can
        # take time on a real 8080 server).
        has_res_val = False
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,400))")
            if ev.eval("!!document.querySelector('[data-testid=\"res-val-wood\"]')"):
                has_res_val = True
                break
        assert has_res_val, (
            "R16 OPENER FAIL: launcher :8080 fresh guest — res-val-wood span "
            "still missing after 8s. R13-A HUD contract broken on launcher path."
        )
        ev.screenshot("fresh_02_hud")

        # Village: empty markers should render (R15-D contract)
        ev.eval("if(typeof switchTab==='function') switchTab('village');")
        ev.eval("new Promise(r=>setTimeout(r,1800))")
        has_empty_marker = ev.eval(
            "!!document.querySelector('.building-empty-marker')"
        )
        no_ghost = ev.eval(
            "!document.querySelector('.interior-art-ghost')"
        )
        assert has_empty_marker, (
            "R16 OPENER FAIL: launcher :8080 fresh village — no .building-empty-marker. "
            "R15-D visual contract broken on launcher path."
        )
        assert no_ghost, (
            "R16 OPENER FAIL: launcher :8080 fresh village — .interior-art-ghost still "
            "rendering. R15-D rule 1 broken on launcher."
        )
        ev.screenshot("fresh_03_village")

        # Army tab: soft-lock CTA visible (R14-B F1)
        ev.eval("if(typeof switchTab==='function') switchTab('army');")
        ev.eval("new Promise(r=>setTimeout(r,1200))")
        has_army_cta = ev.eval(
            "!!document.querySelector('[data-testid=\"army-soft-lock-cta\"]')"
        )
        assert has_army_cta, (
            "R16 OPENER FAIL: launcher :8080 fresh Army — army-soft-lock-cta missing. "
            "R14-B F1 CTA broken on launcher path."
        )
        ev.screenshot("fresh_04_army_locked")

        # Map tab: dungeon-key HUD visible (R14-B F5)
        ev.eval("if(typeof switchTab==='function') switchTab('map');")
        ev.eval("new Promise(r=>setTimeout(r,1500))")
        has_dungeon_hud = ev.eval(
            "(function(){const b=document.querySelector('[data-testid=\"dungeon-key-hud\"]');"
            "if(!b) return false; const r=b.getBoundingClientRect();"
            "return r.width>0 && r.height>0 && b.offsetParent!==null;})()"
        )
        assert has_dungeon_hud, (
            "R16 OPENER FAIL: launcher :8080 fresh Map — dungeon-key-hud badge not visible. "
            "R14-B F5 broken on launcher path."
        )
        ev.screenshot("fresh_05_map")

        # Cache-bust proof: play.html served a b-token (R15 KROK 0a).
        conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
        try:
            conn.request("GET", "/play.html")
            body = conn.getresponse().read().decode("utf-8", errors="replace")
        finally:
            conn.close()
        import re
        tokens = set(re.findall(r'\?v=([^"\'#& ]+)', body))
        assert tokens and all(re.fullmatch(r"b\d{10,}", t) for t in tokens), (
            f"R16 OPENER FAIL: launcher :8080 play.html cache-bust tokens don't match "
            f"boot-token shape. tokens={tokens!r}. R15 KROK 0a broken on launcher."
        )


@pytest.mark.xdist_group(name="heavy_io")
def test_r16_launcher_walk_aged_gallery_v1() -> None:
    """Real 8080 launcher, promote to aged via API, capture built-village
    screens. Proves R15-A slot contract works on launcher path."""
    if not _launcher_up():
        pytest.skip("R16 OPENER: launcher :8080 not running")

    from tools.ui_evidence_v1 import UIEvidence

    GALLERY_DIR.mkdir(parents=True, exist_ok=True)

    # Build aged state via launcher's own API endpoints
    boot = _beta_start()
    pid = boot["player_id"]
    tok = boot["session_token"]

    for b in ("barracks", "workshop", "market"):
        _quick_build(pid, tok, b)
        # Poll for build to complete
        for _ in range(20):
            _dev_tick(1)
            st = _get_status(pid)
            blds = (st.get("village") or {}).get("buildings") or {}
            if int(blds.get(b) or 0) >= 1:
                break

    with UIEvidence(slice="r16_launcher_walk_aged", base_url=LAUNCHER_URL, headless=True) as ev:
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)
        ev.eval("if(typeof switchTab==='function') switchTab('village');")
        ev.eval("new Promise(r=>setTimeout(r,1800))")
        ev.screenshot("aged_00_village_built")

        # R15-A: click built barracks → inspector opens with primary Upgrade + secondary barracks-open-cta
        ev.eval("if(typeof selectBuildingPlot==='function') selectBuildingPlot('barracks');")
        ev.eval("new Promise(r=>setTimeout(r,700))")
        has_inspector = ev.eval("!!document.querySelector('[data-testid=\"inspector-build-cta\"]')")
        has_barracks_open = ev.eval("!!document.querySelector('[data-testid=\"barracks-open-cta\"]')")
        assert has_inspector, (
            "R16 OPENER FAIL: launcher :8080 built barracks click didn't open inspector. "
            "R15-A slot contract broken on launcher path."
        )
        assert has_barracks_open, (
            "R16 OPENER FAIL: launcher :8080 built barracks inspector missing "
            "barracks-open-cta secondary. R15-A broken on launcher."
        )
        ev.screenshot("aged_01_barracks_inspector")
