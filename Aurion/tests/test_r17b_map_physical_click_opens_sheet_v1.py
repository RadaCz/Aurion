"""CONTRACT art. 3 — physical mouse click on a map tile MUST open the panel.

Contract sentence violated (playtest CONTRACT AUDIT 2026-07-16, finding 1):
"MAPA: klik na tile VŽDY otevře panel s kontextovými akcemi".

Root cause of 5 owner reports (R5, R11, R15, R16, contract audit):
map_interact.js called gridWrap.setPointerCapture() on POINTERDOWN. With
pointer capture active, the browser retargets pointerup/mouseup to the
capture element, and Chrome computes the `click` target as the common
ancestor of mousedown/mouseup targets — i.e. .map-grid-wrap, never the
tile. tileEl.onclick therefore NEVER fired for a physical mouse click.
Synthetic el.click() bypasses the pointer pipeline entirely, which is why
every prior test (and the R17 FSM walk) was green while the owner's real
mouse was dead.

Fix under test: capture is deferred until PAN_THRESHOLD is crossed in
pointermove — a plain click never captures, so the native click event
targets the tile; a drag still captures for smooth panning and keeps the
one-shot click suppression.

This test uses Playwright's page.mouse (REAL input pipeline: pointerdown →
pointerup → click through Chrome's event synthesis) — the same physical
path the owner's mouse takes. It must stay the guard that synthetic-click
tests can't be.
"""

from __future__ import annotations

import pytest


def _boot_play(ev, base_url: str, pid: str, tok: str) -> None:
    ev.set_viewport("desktop_hd")
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', "
        f"JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1');"
        f"localStorage.setItem('aurion_onboard_step','done');"
        f"localStorage.setItem('aurion.locale','en');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3500)


def _open_map(ev) -> None:
    ev.eval(
        "Array.from(document.querySelectorAll('button'))"
        ".find(b=>(b.textContent||'').trim()==='Map')?.click()"
    )
    for _ in range(20):
        ev.eval("new Promise(r=>setTimeout(r,300))")
        if ev.eval("!!document.querySelector('.mapgrid .tile')"):
            break


def _visible_tile_center(ev) -> tuple[float, float] | None:
    """Center of the first non-fog, non-home tile whose center is inside the
    viewport and NOT covered by an overlay (checked via elementFromPoint)."""
    return ev.eval(
        """
        (function(){
          const nodes = Array.from(document.querySelectorAll(
            '.mapgrid [data-testid^="map-tile-"]'));
          for (const el of nodes){
            if (el.classList.contains('fog') || el.classList.contains('me')) continue;
            if (!/^map-tile-(-?\\d+)-(-?\\d+)$/.test(el.dataset.testid||'')) continue;
            const r = el.getBoundingClientRect();
            if (r.width < 8 || r.height < 8) continue;
            const cx = r.left + r.width/2, cy = r.top + r.height/2;
            if (cx < 4 || cy < 4 || cx > innerWidth-4 || cy > innerHeight-4) continue;
            const hit = document.elementFromPoint(cx, cy);
            if (!hit || !el.contains(hit) && hit !== el) continue;
            return [cx, cy, el.dataset.testid];
          }
          return null;
        })()
        """
    )


@pytest.mark.xdist_group(name="heavy_io")
def test_r17b_physical_mouse_click_opens_tile_sheet_v1(ui_harness_base_url) -> None:
    """page.mouse.click on a tile center → sheet opens, FSM = SHEET_OPEN."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r17b_physical_click", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)
        _open_map(ev)

        hit = _visible_tile_center(ev)
        assert hit, "R17b pre: no visible non-fog tile center found in viewport"
        cx, cy, testid = float(hit[0]), float(hit[1]), hit[2]

        # REAL mouse click through Chrome's input pipeline. This is the
        # exact path owner's physical mouse takes: pointerdown → pointerup →
        # click synthesis (target = common ancestor of down/up targets).
        ev.page.mouse.click(cx, cy)

        sheet_open = False
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"]')"):
                sheet_open = True
                break
        fsm_state = ev.eval(
            "typeof MapSelectionFSM!=='undefined' ? MapSelectionFSM.state : 'NO_FSM'"
        )
        assert sheet_open, (
            f"CONTRACT art.3 FAIL: physical mouse click on {testid} at "
            f"({cx:.0f},{cy:.0f}) did NOT open map-tile-modal (FSM={fsm_state!r}). "
            f"'klik na tile VŽDY otevře panel' violated — owner's 5x-reported bug."
        )
        assert fsm_state == "SHEET_OPEN", (
            f"R17b FAIL: sheet visible but FSM state is {fsm_state!r}, expected SHEET_OPEN"
        )
        ev.screenshot("r17b_sheet_after_physical_click")


@pytest.mark.xdist_group(name="heavy_io")
def test_r17b_physical_drag_still_pans_and_does_not_select_v1(ui_harness_base_url) -> None:
    """Regression guard for R6 P1-3: a drag starting on a tile must still pan the
    map AND must NOT select the tile (click suppression).

    Driven by a dispatched PointerEvent stream, not page.mouse. Measured in this
    headless harness (2026-07-22): Playwright's page.mouse delivers the pre-`down`
    pointermove but then drops EVERY post-`down` pointermove and the pointerup
    (pd=1, pm=1, pu=0), so a mouse drag never crosses PAN_THRESHOLD and the pan
    offset stays 0 — a harness artefact, not a product bug. A synthetic pointerdown
    → pointermove×N (past the 5px threshold) → pointerup runs the app's REAL pan
    handlers on .map-grid-wrap (unlike el.click(), which bypasses the pointer
    pipeline). The follow-up real `click` then exercises the genuine one-shot
    click-suppression the drag installs on pointerup — if suppression were broken
    the click would reach tileEl.onclick and open the sheet.
    """
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r17b_drag_pans", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)
        _open_map(ev)

        hit = _visible_tile_center(ev)
        assert hit, "R17b pre: no visible non-fog tile center found in viewport"
        cx, cy = float(hit[0]), float(hit[1])

        drag = ev.eval(
            f"""
            (function(){{
              const tgt = document.elementFromPoint({cx},{cy})
                        || document.querySelector('.map-grid-wrap');
              if(!tgt) return {{err:'no_target'}};
              const pe = (type,x,y) => tgt.dispatchEvent(new PointerEvent(type,{{
                bubbles:true, cancelable:true, composed:true, pointerId:1,
                pointerType:'mouse', clientX:x, clientY:y, button:0,
                buttons: type==='pointerup' ? 0 : 1
              }}));
              pe('pointerdown',{cx},{cy});
              for(let i=1;i<=12;i++) pe('pointermove',{cx}+10*i,{cy}+5*i);  // 120px, crosses PAN_THRESHOLD
              pe('pointerup',{cx}+120,{cy}+60);
              // Real click a physical drag-release emits — must be suppressed by the drag.
              tgt.dispatchEvent(new MouseEvent('click',{{bubbles:true,cancelable:true,clientX:{cx}+120,clientY:{cy}+60}}));
              return {{ok:true}};
            }})()
            """
        )
        assert drag.get("ok"), f"R17b pre: synthetic pointer drag setup failed ({drag!r})"
        ev.eval("new Promise(r=>setTimeout(r,400))")

        transform = ev.eval(
            "(document.querySelector('.mapgrid')||{}).style ? "
            "document.querySelector('.mapgrid').style.transform : ''"
        )
        assert "translate(" in (transform or ""), (
            f"R17b FAIL: drag did not pan the map (transform={transform!r}) — "
            f"R6 P1-3 regression."
        )
        panned_nonzero = ev.eval(
            "Math.abs(Number(S._mapPanX)||0)+Math.abs(Number(S._mapPanY)||0) > 20"
        )
        assert panned_nonzero, "R17b FAIL: pan offset stayed ~0 after 120px pointer drag"

        sheet_open = ev.eval(
            "!!document.querySelector('.map-bottom-sheet.open')"
        )
        assert not sheet_open, (
            "R17b FAIL: drag ending on a tile SELECTED it (click suppression "
            "broken) — drag must never select."
        )
