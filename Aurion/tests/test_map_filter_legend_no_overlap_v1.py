"""Round-7 P1-5 (owner: "levé panely mapy (filtr chipy + legenda) se
překrývají navzájem"). Verify at BOTH 1280×800 and 1920×1080.

Root cause: `.map-filter-bar` is `position:absolute; top:10px; left:50%`
inherited from the non-fullscreen shell rule. In fullscreen rails-visible
mode it lands inside grid-area:filters (left column) but ignores the
column's height budget — filter chip content overflows down into
grid-area:legend, visually overlapping.

Fix: in the fullscreen 3-column grid layout, force `.map-filter-bar` to
`position:static` so it flows within its grid area alongside the legend.

Test: uncollapse rails (click #mapRailsToggle), measure both elements,
assert no horizontal+vertical intersection.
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


def _check_no_overlap(ev) -> None:
    """Uncollapse rails and assert filter-bar / legend don't overlap."""
    ev.eval(
        "Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()"
    )
    for _ in range(20):
        ev.eval("new Promise(r=>setTimeout(r,500))")
        if ev.eval("!!document.querySelector('.map-grid-wrap')"):
            break
    # Uncollapse rails so filter+legend become visible
    ev.eval("(function(){const b=document.getElementById('mapRailsToggle'); if(b) b.click();})()")
    ev.eval("new Promise(r=>setTimeout(r,1000))")

    geom = ev.eval(
        """
        (function(){
          const rect = el => el ? el.getBoundingClientRect().toJSON() : null;
          return {
            vp: {w: window.innerWidth, h: window.innerHeight},
            filter: rect(document.querySelector('.map-filter-bar')),
            legend: rect(document.querySelector('.map-type-legend')),
          };
        })();
        """
    )
    f = geom["filter"]
    l = geom["legend"]
    assert f, f"P1-5 pre: no .map-filter-bar visible at {geom['vp']}"
    assert l, f"P1-5 pre: no .map-type-legend visible at {geom['vp']}"

    h_over = min(f["right"], l["right"]) - max(f["left"], l["left"])
    v_over = min(f["bottom"], l["bottom"]) - max(f["top"], l["top"])
    if h_over > 0 and v_over > 0:
        raise AssertionError(
            f"P1-5 FAIL at {geom['vp']}: filter and legend OVERLAP "
            f"(hOverlap={h_over}, vOverlap={v_over}). "
            f"filter={f!r} legend={l!r}"
        )


@pytest.mark.xdist_group(name="ui_harness")
@pytest.mark.skipif(not _preview_up(), reason="preview :8099 not running")
def test_filter_legend_no_overlap_1280x800_v1() -> None:
    from tools.ui_evidence_v1 import UIEvidence
    with UIEvidence(slice="p1_5_filter_legend_1280", headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot.get("player_id")
        tok = boot.get("session_token")
        assert pid and tok
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        _check_no_overlap(ev)
        ev.screenshot("after")


@pytest.mark.xdist_group(name="ui_harness")
@pytest.mark.skipif(not _preview_up(), reason="preview :8099 not running")
def test_filter_legend_no_overlap_1920x1080_v1() -> None:
    from tools.ui_evidence_v1 import UIEvidence
    with UIEvidence(slice="p1_5_filter_legend_1920", headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot.get("player_id")
        tok = boot.get("session_token")
        assert pid and tok
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        _check_no_overlap(ev)
        ev.screenshot("after")
