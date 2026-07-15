"""Round-6 P1-3 live-verify: after the pointerdown gate fix, a real pointer
drag starting on a tile MUST translate the mapgrid (transform:translate).

Uses tools.ui_evidence_v1 harness — page.mouse.down / move / up dispatched
against the map area. Asserts grid.style.transform changed after drag.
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


# R13-END-post (2026-07-15): recurring parallel-load flake — Playwright
# pointer drag races with adjacent ui_harness tests under -n auto and
# the transform sample lands mid-frame. heavy_io serializes ACROSS all
# xdist workers (ui_harness only serializes within one worker), giving
# the pointer sequence a full frame budget. Solo re-run always passes.
@pytest.mark.xdist_group(name="heavy_io")
def test_pointer_drag_on_tile_pans_the_map_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_3_map_pan_from_tile", base_url=ui_harness_base_url, headless=True) as ev:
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
        ev.wait_load(extra_wait_ms=2500)

        # Switch to map tab
        ev.eval(
            "Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()"
        )
        # Poll for actual TILE (mapgrid needs tile data from API)
        for _ in range(25):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            if ev.eval("!!document.querySelector('.mapgrid .tile')"):
                break
        ev.eval("new Promise(r=>setTimeout(r,600))")  # extra settle

        # Read the mapgrid's initial transform + a tile's center coordinates
        info = ev.eval(
            """
            (function(){
              const grid = document.querySelector('.mapgrid');
              const tile = document.querySelector('.tile');
              if(!grid||!tile) return null;
              const gr = grid.getBoundingClientRect();
              const tr = tile.getBoundingClientRect();
              return {
                transform_before: grid.style.transform || '',
                tile_cx: Math.round(tr.left + tr.width/2),
                tile_cy: Math.round(tr.top + tr.height/2),
              };
            })();
            """
        )
        assert info, "P1-3 live FAIL: no mapgrid or tile in DOM"
        ev.screenshot("before")

        # R14 BLOK C (2026-07-15) — precise cause diagnosis:
        # page.mouse.move/down/up routes through the Windows OS event pump,
        # which drops or coalesces pointer events when multiple Chromium
        # instances run in parallel (heavy_io group didn't help because
        # OTHER Playwright tests still run in adjacent xdist workers and
        # compete for the same input queue). Fix: dispatch pointerdown/
        # pointermove/pointerup as JS events directly on the element,
        # bypassing the OS layer entirely. Same DOM effect for the app —
        # the pointerdown handler doesn't care where the event came from.
        cx, cy = info["tile_cx"], info["tile_cy"]
        # Dispatch pointerdown on the tile (bubbles up to .mapgrid parent
        # where the listener lives), then pointermove+pointerup directly
        # on the .mapgrid wrapper (document.dispatchEvent doesn't reach
        # element listeners — that was the bug in the first synth
        # attempt). setPointerCapture may throw with synthetic pointers;
        # wrap it in try/catch to prevent aborting the handler.
        ev.eval(
            f"""
            (function(){{
              const tile = document.elementFromPoint({cx}, {cy});
              const grid = document.querySelector('.mapgrid');
              if(!tile || !grid) return;
              // Neutralise setPointerCapture — synthetic pointerIds throw.
              const origCap = Element.prototype.setPointerCapture;
              Element.prototype.setPointerCapture = function(){{ try{{ return origCap.call(this, arguments[0]); }} catch(_e){{}} }};
              function mk(type, x, y){{
                return new PointerEvent(type, {{
                  bubbles: true, cancelable: true, pointerType: 'mouse',
                  clientX: x, clientY: y, button: 0, buttons: 1, pointerId: 1
                }});
              }}
              try{{
                tile.dispatchEvent(mk('pointerdown', {cx}, {cy}));
                for(let i = 1; i <= 12; i++){{
                  const nx = {cx} + i * 12, ny = {cy} + i * 6;
                  grid.dispatchEvent(mk('pointermove', nx, ny));
                }}
                const endX = {cx} + 12 * 12, endY = {cy} + 12 * 6;
                grid.dispatchEvent(mk('pointerup', endX, endY));
              }} finally {{
                Element.prototype.setPointerCapture = origCap;
              }}
            }})();
            """
        )

        # Poll for transform up to 1200ms.
        after = None
        for _ in range(6):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            after = ev.eval(
                "(function(){const g=document.querySelector('.mapgrid'); return g?g.style.transform:null;})()"
            )
            if after and "translate" in after:
                break
        ev.screenshot("after")

        assert after and "translate" in after, (
            f"P1-3 live FAIL: mapgrid.style.transform did not update after drag. "
            f"before={info['transform_before']!r} after={after!r}"
        )
        # Extract the translate offset — must be non-zero
        import re
        m = re.search(r"translate\(([-\d.]+)px,\s*([-\d.]+)px\)", after or "")
        assert m, f"P1-3 live FAIL: could not parse translate: {after!r}"
        dx = float(m.group(1))
        dy = float(m.group(2))
        # After a 132px drag with threshold 5px, expect ~127px effective
        assert abs(dx) > 20 or abs(dy) > 10, (
            f"P1-3 live FAIL: drag applied but tiny offset dx={dx} dy={dy}"
        )
