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

        # Simulate a real pointer drag on the tile — 120px right, 60px down.
        # R13-END-post: added inter-step ev.eval sleeps so pointermove events
        # actually dispatch under parallel Playwright load (Chromium can
        # coalesce mouse events when frames back up).
        page = ev.page
        page.mouse.move(info["tile_cx"], info["tile_cy"])
        page.mouse.down()
        ev.eval("new Promise(r=>setTimeout(r,50))")
        # Step through to trigger pointermove threshold
        for i in range(1, 12):
            page.mouse.move(info["tile_cx"] + i * 12, info["tile_cy"] + i * 6)
            ev.eval("new Promise(r=>setTimeout(r,20))")
        page.mouse.up()

        # Poll for transform up to 1200ms (was single 400ms wait — fragile
        # when frames are throttled under load).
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
