"""Round-11 R11-0 (owner: "tile nejde vybrat, nebo vybereš, ale nejde
poslat scout ani raid" — screenshot 15.7. shows selected tile 1|-2 with
NO modal). Regression from 2b0aa38 (P1-4 auto-reopen fix).

Root cause: `openMapBottomSheet` calls `closeMapBottomSheet` defensively
at its own entry (`game_modal.js:66`) to wipe any stale sheet before
mounting a new one. `closeMapBottomSheet` sets `S._selClosed=true` as a
side effect (blocks the auto-reopen loop). So EVERY user-initiated open
immediately flips the flag to true. Then when the periodic 6-second
`renderMap()` runs, `$("#view").innerHTML=""` destroys the entire
`.map-scene-full` container INCLUDING the bottom-sheet DOM, and the
auto-reopen guard at world.js:677 skips restoration because
`_selClosed=true`. Result: tile stays `.sel`, modal is gone, user
appears frozen.

Failing-first proof (verified locally by commenting out the fix): this
test's Step-D assertion — "modal reopens for the NEW tile" — went RED
because `openMapBottomSheet` set `_selClosed=true` inside selectTile,
and the follow-up renderMap wiped the sheet DOM. Fix in game_modal.js
splits sheet-DOM cleanup from the intent flag: openMapBottomSheet uses
a private helper that only removes .open + clears innerHTML, without
touching S._selClosed. Public closeMapBottomSheet still owns the flag.

Additional guard: renderMap's else-branch (world.js:686) re-mounts the
bottom sheet if it's missing after a wipe, so background refresh no
longer erases user's active modal.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_map_tile_reselect_reopens_modal_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_map_reselect", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot["player_id"]
        tok = boot["session_token"]

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        # Switch to Map tab
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,400))")
            if ev.eval("!!document.querySelector('.mapgrid .tile:not(.map-cell-void)')"):
                break

        # Pick two DIFFERENT real tiles for clicks.
        tiles = ev.eval(
            """
            (function(){
              const nodes = Array.from(document.querySelectorAll('.mapgrid .tile[data-testid^="map-tile-"]'))
                .filter(el => !el.classList.contains('map-cell-void') && !el.classList.contains('map-cell-me') && !el.classList.contains('unknown'));
              const uniq = nodes.slice(0,20).map(el => el.getAttribute('data-testid'));
              return uniq;
            })();
            """
        )
        assert isinstance(tiles, list) and len(tiles) >= 2, f"R11-0 pre: need 2+ real tiles, got {tiles!r}"
        tid_a, tid_b = tiles[0], tiles[1]

        # ── STEP A: click tile A → modal opens ──────────────────────────
        ev.eval(f'document.querySelector(\'[data-testid=\"{tid_a}\"]\')?.click()')
        ev.eval("new Promise(r=>setTimeout(r,700))")
        modal_a = ev.eval("!!document.querySelector('.map-bottom-sheet.open, #gameModalRoot.open')")
        assert modal_a, f"R11-0 STEP A FAIL: modal did not open for {tid_a}"
        ev.screenshot("after_step_a")

        # ── STEP B: close via × ────────────────────────────────────────
        ev.eval("(document.querySelector('.game-modal-close') || document.querySelector('#gameModalRoot .close-btn'))?.click()")
        ev.eval("new Promise(r=>setTimeout(r,500))")
        modal_after_close = ev.eval("!!document.querySelector('.map-bottom-sheet.open, #gameModalRoot.open')")
        assert not modal_after_close, "R11-0 STEP B FAIL: modal stayed open after ×"

        # ── STEP C: force a background renderMap (simulates 6s auto-refresh
        # that used to wipe the sheet). ─────────────────────────────────
        ev.eval("if(typeof renderMap==='function') renderMap();")
        ev.eval("new Promise(r=>setTimeout(r,600))")
        modal_after_refresh = ev.eval("!!document.querySelector('.map-bottom-sheet.open, #gameModalRoot.open')")
        assert not modal_after_refresh, "R11-0 STEP C FAIL: modal auto-reopened after user × (P1-4 promise broken)"

        # ── STEP D: click a DIFFERENT tile → modal must reopen ─────────
        # This is the exact operation owner said was broken: after
        # dismissing modal, clicking any other tile did nothing.
        # Instrument: capture sheet-open transitions for the next 1500ms
        # so we can see if the sheet flickers on-then-off.
        ev.eval("""
        (function(){
          window.__r11_trace = [];
          const stamp = () => window.__r11_trace.push({
            t: window.__r11_trace.length,
            sheetOpen: !!document.querySelector('.map-bottom-sheet.open'),
            sheetExists: !!document.querySelector('.map-bottom-sheet'),
            selClosed: window.S && S._selClosed,
            sSelXY: window.S && S.sel ? [S.sel.x,S.sel.y] : null,
          });
          for (let i=0;i<20;i++) setTimeout(stamp, i*80);
        })();
        """)
        ev.eval(f'document.querySelector(\'[data-testid=\"{tid_b}\"]\')?.click()')
        ev.eval("new Promise(r=>setTimeout(r,1700))")
        trace = ev.eval("window.__r11_trace || []")
        d_state = ev.eval(
            """
            (function(){
              return {
                sheetExists: !!document.querySelector('.map-bottom-sheet'),
                sheetOpen: !!document.querySelector('.map-bottom-sheet.open'),
                gameModalOpen: !!document.querySelector('#gameModalRoot.open'),
                anyOpenSheet: document.querySelectorAll('.map-bottom-sheet').length,
                sSel: window.S && S.sel ? {x:S.sel.x,y:S.sel.y} : null,
                selClosed: window.S && S._selClosed,
                mapSceneStill: !!document.querySelector('.map-scene-full'),
              };
            })();
            """
        )
        modal_b = bool(d_state.get("sheetOpen") or d_state.get("gameModalOpen"))
        assert modal_b, (
            f"R11-0 STEP D FAIL: modal did not reopen after clicking DIFFERENT tile {tid_b} "
            f"(owner's exact bug from 15.7. playtest).\n  d_state={d_state!r}\n  trace={trace!r}"
        )

        # ── STEP E: even a background renderMap must NOT wipe the active modal ──
        ev.eval("if(typeof renderMap==='function') renderMap();")
        ev.eval("new Promise(r=>setTimeout(r,600))")
        modal_survived = ev.eval("!!document.querySelector('.map-bottom-sheet.open, #gameModalRoot.open')")
        assert modal_survived, (
            "R11-0 STEP E FAIL: background renderMap destroyed the user's active tile modal. "
            "Root cause: $('#view').innerHTML='' wipes the .map-scene-full container that "
            "holds the sheet, and auto-reopen was blocked by _selClosed=true (set by "
            "openMapBottomSheet's internal close)."
        )
        ev.screenshot("after_step_e")
