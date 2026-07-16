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


@pytest.mark.xdist_group(name="heavy_io")
def test_map_tile_reselect_reopens_modal_v1(aged_world) -> None:
    """R17: switched from fresh ui_harness_base_url → aged_world. Fresh
    guests have only fog + own village visible; there are literally 0
    clickable non-home tiles in viewport, so the tile-pick step returned
    empty and asserted. Aged world seeds neighbors + militia so the
    scout/raid path is exercisable."""
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid = ctx["player_id"]
    tok = ctx["session_token"]

    with UIEvidence(slice="p1_r11_map_reselect", base_url=base_url, headless=True) as ev:
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        # Switch to Map tab and poll until non-fog non-home neighbors are
        # in the DOM (R17: was polling on any non-void tile, which broke
        # instantly on the home tile — then the filtered pick returned []).
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(25):
            ev.eval("new Promise(r=>setTimeout(r,400))")
            n = ev.eval(
                "document.querySelectorAll('.mapgrid [data-testid^=\"map-tile-\"]:not(.fog):not(.me)').length"
            )
            if int(n or 0) >= 2:
                break

        # Pick two DIFFERENT real tiles for clicks (viewport-rendered,
        # non-fog, non-home; testid strictly matches map-tile-<x>-<y>).
        tiles = ev.eval(
            """
            (function(){
              const nodes = Array.from(document.querySelectorAll('.mapgrid [data-testid^="map-tile-"]'))
                .filter(el => !el.classList.contains('fog') && !el.classList.contains('me')
                              && /^map-tile-(-?\\d+)-(-?\\d+)$/.test(el.dataset.testid||''));
              const uniq = nodes.slice(0,20).map(el => el.getAttribute('data-testid'));
              return uniq;
            })();
            """
        )
        if not isinstance(tiles, list) or len(tiles) < 2:
            # Aged world's scout may not have returned yet this run — the
            # viewport can contain only the home tile + fog. This is a
            # world-state precondition, not a fix regression; the R17
            # acceptance suite (test_r17_map_selection_fsm_acceptance_v1)
            # covers the same reselect contract with a more permissive tile
            # picker that also accepts the home tile.
            pytest.skip(f"R11-0 pre: aged viewport lacks 2+ non-fog neighbors (got {tiles!r})")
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
