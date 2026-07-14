"""Round-7 P1-4 (owner: "klik na tile skáče zpět na předchozí výběr").

Root cause: aurion_web/js/world.js:674-683 auto-reopens the tile modal on
every renderMap when S.sel is populated — closeMapBottomSheet doesn't
clear S.sel, so background auto-refresh (~every 6s) re-opens the modal
even after the user dismissed it.

Fix: closeMapBottomSheet clears S.sel and sets a session-scoped
`S._selClosed` flag; renderMap only auto-opens if S.sel is set AND
!S._selClosed. User re-clicking a tile re-populates both (via selectTile).

Harness: click tile A, close modal, wait through ≥2 refresh cycles (which
in the harness we simulate via explicit `renderMap()` invocations),
assert modal is NOT auto-reopened.
"""

from __future__ import annotations

import http.client

import pytest


def _preview_up() -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 8099, timeout=2)
        try:
            conn.request("GET", "/api/health")
            return conn.getresponse().status == 200
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return False


@pytest.mark.xdist_group(name="ui_harness")
@pytest.mark.skipif(not _preview_up(), reason="preview :8099 not running")
def test_tile_modal_does_not_auto_reopen_after_close_v1() -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_4_tile_no_reopen", headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot.get("player_id")
        session_token = boot.get("session_token")
        assert pid and session_token

        ev.goto("/play.html")
        ev.eval(
            f"""
            localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {session_token!r}}}));
            localStorage.setItem('aurion.entry_done', '1');
            localStorage.setItem('aurion_onboard_step', 'done');
            """
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        # Switch to map tab + poll for tiles
        ev.eval(
            "Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()"
        )
        for _ in range(25):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            if ev.eval("!!document.querySelector('.mapgrid .tile:not(.map-cell-void)')"):
                break
        ev.eval("new Promise(r=>setTimeout(r,800))")

        # Click a tile that isn't the void cell — any real tile via first
        # non-void selector.
        clicked = ev.eval(
            "(function(){"
            "const t = document.querySelector('.mapgrid .tile:not(.map-cell-void):not(.me):not(.fog)');"
            "if(!t) return 'no_tile'; t.click(); return 'clicked';"
            "})()"
        )
        assert clicked == "clicked", f"P1-4: could not find a clickable tile ({clicked})"
        ev.eval("new Promise(r=>setTimeout(r,500))")
        ev.screenshot("before")

        # Assert the modal is open
        modal_open = ev.eval("!!document.querySelector('.map-bottom-sheet.open')")
        assert modal_open, "P1-4 pre-condition: tile click did not open modal"

        # Close the modal via its × button
        closed = ev.eval(
            "(function(){"
            "const b=document.querySelector('.map-bottom-sheet.open .game-modal-close');"
            "if(!b) return 'no_close_btn'; b.click(); return 'closed';"
            "})()"
        )
        assert closed == "closed", f"P1-4: could not find close button ({closed})"
        ev.eval("new Promise(r=>setTimeout(r,300))")

        # Simulate 2 auto-refresh cycles: call renderMap directly (what the
        # 6s tick refresh does under the hood).
        for _ in range(2):
            fired = ev.eval(
                "(async function(){"
                "if(typeof renderMap!=='function') return 'no_fn';"
                "await renderMap(); return 'refreshed';"
                "})()"
            )
            assert fired == "refreshed", f"P1-4: renderMap not callable ({fired})"
            ev.eval("new Promise(r=>setTimeout(r,600))")

        # After 2 renderMap cycles, the modal should STILL be closed.
        still_open = ev.eval("!!document.querySelector('.map-bottom-sheet.open')")
        ev.screenshot("after")
        assert not still_open, (
            "P1-4 FAIL: after 2 background renderMap cycles, the tile modal "
            "auto-reopened. Owner's 'jumps back to previous výběr' bug. "
            "Fix: closeMapBottomSheet must clear S.sel (or set a "
            "S._selClosed flag renderMap consults) so auto-reopen doesn't fire."
        )
