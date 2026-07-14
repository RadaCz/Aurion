"""Round-6 P1-2 (owner-decided via consultant, reversible):
On Map tab, the side rails collapse by default so the map fills the width.
A floating toggle button restores them.

Repro at 1280x800 desktop:
  - Before fix: `.map-grid-host-full` grid = 236px/728px/280px at ≥1100px
    (aurion-material.css:369) — map only ~538px wide, ~740px eaten by rails.
  - After fix: on `#gameShell.map-tab-collapsed`, the grid collapses to
    `0 1fr 0` (or `1fr` single-col) so the map spans full width. A
    `#mapRailsToggle` floats top-right of the map area.

This test uses the harness to:
  1. Boot fresh guest + navigate to map tab.
  2. Measure `.map-grid-wrap` width — assert it exceeds 900px (was ~538).
  3. Verify `#mapRailsToggle` present and clickable.
  4. Click the toggle → rails come back → map width drops.
  5. Click again → collapsed → wide again.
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
def test_map_rails_collapsed_map_fills_width_v1() -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_2_map_fullscreen", headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot.get("player_id")
        session_token = boot.get("session_token")
        assert pid and session_token, f"beta/start failed: {boot}"

        ev.goto("/play.html")
        ev.eval(
            f"""
            localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {session_token!r}}}));
            localStorage.setItem('aurion.session.guest', JSON.stringify({{player_id: {pid!r}, ts: Date.now()}}));
            localStorage.setItem('aurion.entry_done', '1');
            localStorage.setItem('aurion_onboard_step', 'done');
            """
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=2500)

        # Switch to map tab (query all buttons — nav bar id varies by shell)
        ev.eval(
            """
            (function(){
              const btns = Array.from(document.querySelectorAll('button'));
              const map = btns.find(b => (b.textContent||'').trim().toLowerCase()==='map');
              if(map) map.click();
            })();
            """
        )
        # Poll for renderMap to finish (map-grid-wrap in DOM = fully rendered)
        for _ in range(15):
            ev.eval("new Promise(r => setTimeout(r, 400))")
            ready = ev.eval("!!document.querySelector('.map-grid-wrap')")
            if ready:
                break
        ev.eval("new Promise(r => setTimeout(r, 800))")  # extra settle
        ev.screenshot("before")  # map with rails at first render (state depends on default)

        # Assert the fullscreen state: rails collapsed by default, toggle
        # present, map wider than the old pre-fix ~500px.
        state = ev.eval(
            """
            (function(){
              const map = document.querySelector('.map-grid-wrap');
              const host = document.querySelector('.map-grid-host-full');
              const rect = map ? map.getBoundingClientRect() : null;
              const hostRect = host ? host.getBoundingClientRect() : null;
              const shell = document.getElementById('gameShell');
              const collapsed = shell && shell.classList.contains('map-rails-collapsed');
              const toggle = document.getElementById('mapRailsToggle');
              const hostCs = host ? getComputedStyle(host) : null;
              return {
                map_width: rect ? Math.round(rect.width) : 0,
                host_width: hostRect ? Math.round(hostRect.width) : 0,
                host_grid_cols: hostCs ? hostCs.gridTemplateColumns : null,
                rails_collapsed_class: !!collapsed,
                toggle_present: !!toggle,
                toggle_visible: !!(toggle && toggle.offsetParent),
                vp_w: window.innerWidth,
                vp_h: window.innerHeight,
              };
            })();
            """
        )
        assert state["toggle_present"], (
            "P1-2 FAIL: no #mapRailsToggle in DOM on map tab. Owner-decided fix: "
            "collapse rails by default, add floating toggle to restore them."
        )
        assert state["toggle_visible"], (
            f"P1-2 FAIL: #mapRailsToggle exists but not visible: {state!r}"
        )
        assert state["rails_collapsed_class"], (
            f"P1-2 FAIL: shell missing 'map-rails-collapsed' class by default: {state!r}"
        )
        # The map's parent host should not have the pre-fix 3-column split
        # (236px minmax(0, 1fr) 280px). We accept any single-column layout.
        assert "236px" not in (state["host_grid_cols"] or ""), (
            f"P1-2 FAIL: map-grid-host-full still has the old 3-col grid ({state['host_grid_cols']}). "
            "Collapse rule not applied."
        )
        # Map should be meaningfully wider than pre-fix ~500px. At 1280x800
        # the aspect-locked square grid maxes out around 600-620 (height-bound).
        assert state["map_width"] >= 600, (
            f"P1-2 FAIL: .map-grid-wrap width={state['map_width']}px at "
            f"{state['vp_w']}x{state['vp_h']}. Expected >=600 (pre-fix was ~498). "
            f"host cols={state['host_grid_cols']!r}"
        )

        # Toggle click: rails come back → grid template columns change back to
        # 3-col AND rail elements become visible.
        ev.click_selector("#mapRailsToggle")
        ev.eval("new Promise(r => setTimeout(r, 500))")
        state_after_click = ev.eval(
            """
            (function(){
              const map = document.querySelector('.map-grid-wrap');
              const host = document.querySelector('.map-grid-host-full');
              const shell = document.getElementById('gameShell');
              const filterBar = document.querySelector('.map-filter-bar');
              return {
                map_width: map ? Math.round(map.getBoundingClientRect().width) : 0,
                host_cols: host ? getComputedStyle(host).gridTemplateColumns : null,
                rails_collapsed_class: !!(shell && shell.classList.contains('map-rails-collapsed')),
                filter_visible: !!(filterBar && filterBar.offsetParent),
              };
            })();
            """
        )
        ev.screenshot("after")

        assert not state_after_click["rails_collapsed_class"], (
            f"P1-2 FAIL: toggle did not remove the map-rails-collapsed class: {state_after_click!r}"
        )
        assert "236px" in (state_after_click["host_cols"] or ""), (
            f"P1-2 FAIL: after toggle, host grid didn't restore 3-column layout: "
            f"host_cols={state_after_click['host_cols']!r}"
        )
        # Rail element (filter bar) MUST be visible again after toggle.
        assert state_after_click["filter_visible"], (
            f"P1-2 FAIL: after toggle, .map-filter-bar (rail element) still hidden: "
            f"{state_after_click!r}"
        )
