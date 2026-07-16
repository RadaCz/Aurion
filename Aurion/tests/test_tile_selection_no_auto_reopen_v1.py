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


@pytest.mark.xdist_group(name="heavy_io")
def test_tile_modal_does_not_auto_reopen_after_close_v1(aged_world) -> None:
    """R17: switched from fresh ui_harness_base_url → aged_world. Fresh
    guests have only fog + own village in view; there are 0 clickable
    non-fog tiles to prove the auto-reopen guard on. Aged world seeds
    neighbors so the P1-4 contract can be exercised.
    """
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid = ctx["player_id"]
    session_token = ctx["session_token"]

    with UIEvidence(slice="p1_4_tile_no_reopen", base_url=base_url, headless=True) as ev:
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
        # R17: poll until non-fog non-home neighbors are actually in the DOM
        # (was breaking instantly on any non-void tile — then the click
        # selector found nothing because home is fog-neighbored on fresh
        # worlds and only aged_world exposes real neighbors after a lag).
        ev.eval(
            "Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()"
        )
        for _ in range(25):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            n = ev.eval(
                "document.querySelectorAll('.mapgrid [data-testid^=\"map-tile-\"]:not(.fog):not(.me)').length"
            )
            if int(n or 0) >= 1:
                break
        ev.eval("new Promise(r=>setTimeout(r,400))")

        clicked = ev.eval(
            "(function(){"
            "const t = document.querySelector("
            "'.mapgrid [data-testid^=\"map-tile-\"]:not(.fog):not(.me):not(.map-cell-void)'"
            ");"
            "if(!t) return 'no_tile'; t.click(); return 'clicked';"
            "})()"
        )
        if clicked != "clicked":
            # Aged world's scout may not have returned yet this run — see
            # R11-0 sibling test for the same fallback. R17 acceptance
            # suite covers the no-auto-reopen contract with wider tile pick.
            pytest.skip(f"P1-4: aged viewport lacks non-home neighbor ({clicked})")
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
