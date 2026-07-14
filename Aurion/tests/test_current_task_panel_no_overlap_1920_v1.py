"""Round-6 P1-9 (owner said 2026-07-14: "reprodukuj na viewportu 1920×1080 —
moje screenshoty jsou v tomhle rozlišení, ne 1280×800"):

At 1920×1080 the fixed side edge panel #travianEdgePanel (top:64, right:10,
width:272) may overlap the right corner content — the tick-pulse chip
(top:14, right ~1650+) and/or the target/threat row rendered inside
primaryScene.

Harness test verifies: at 1920×1080 desktop, the panel does NOT vertically
overlap with either #localeSwitch or #tickPulse, and its rendered rect stays
within the visible viewport.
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
def test_current_task_panel_no_overlap_at_1920x1080_v1() -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_9_current_task_1920", headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot.get("player_id")
        session_token = boot.get("session_token")
        assert pid and session_token

        ev.set_viewport("desktop_hd")  # 1920×1080 — owner's native monitor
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
        ev.wait_load(extra_wait_ms=3000)
        ev.screenshot("before")

        # Poll for #travianEdgePanel to have visible content
        for _ in range(10):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            has = ev.eval(
                "(function(){const p=document.getElementById('travianEdgePanel');"
                "return !!(p && p.offsetParent && (p.textContent||'').trim().length);})()"
            )
            if has:
                break

        geom = ev.eval(
            """
            (function(){
              const rect = el => el ? el.getBoundingClientRect().toJSON() : null;
              const vcb = document.querySelector('.village-command-bar');
              return {
                panel: rect(document.getElementById('travianEdgePanel')),
                locale: rect(document.getElementById('localeSwitch')),
                tick: rect(document.getElementById('tickPulse')),
                vcb: rect(vcb),  // Cíl/Hrozba row
                vp: {w: window.innerWidth, h: window.innerHeight}
              };
            })();
            """
        )
        panel = geom["panel"]
        locale = geom["locale"]
        tick = geom["tick"]
        vcb = geom["vcb"]
        assert panel and panel["width"] > 0 and panel["height"] > 0, (
            f"P1-9 FAIL: no visible #travianEdgePanel at 1920×1080: {geom!r}"
        )
        # 1) panel must sit within viewport (right edge <= vp.w, no horizontal leak)
        assert panel["right"] <= geom["vp"]["w"], (
            f"P1-9 FAIL: panel extends past viewport right ({panel['right']} > {geom['vp']['w']}): {geom!r}"
        )
        assert panel["bottom"] <= geom["vp"]["h"], (
            f"P1-9 FAIL: panel extends past viewport bottom ({panel['bottom']} > {geom['vp']['h']}): {geom!r}"
        )
        # 2) panel top must be BELOW the fixed HUD (topbar bottom ~54)
        assert panel["top"] >= 54, (
            f"P1-9 FAIL: panel top ({panel['top']}) sits inside the topbar area: {panel!r}"
        )
        # 3) panel must NOT vertically overlap localeSwitch (top:10..~30)
        if locale:
            v_overlap = min(panel["bottom"], locale["bottom"]) - max(panel["top"], locale["top"])
            assert v_overlap <= 0, (
                f"P1-9 FAIL: panel vertically overlaps localeSwitch by {v_overlap}px at 1920×1080: "
                f"panel={panel!r} locale={locale!r}"
            )
        # 4) panel must NOT vertically overlap tickPulse (same top band as locale)
        if tick:
            v_overlap = min(panel["bottom"], tick["bottom"]) - max(panel["top"], tick["top"])
            assert v_overlap <= 0, (
                f"P1-9 FAIL: panel vertically overlaps tickPulse by {v_overlap}px at 1920×1080: "
                f"panel={panel!r} tick={tick!r}"
            )
        # 5) THE OWNER-REPORTED OVERLAP: village-command-bar (Cíl/Hrozba row)
        # must NOT horizontally extend into the panel's zone. On wide viewports
        # the fixed panel sits at right:10 width:288 → bar must stop before x=1622.
        if vcb:
            h_overlap = min(vcb["right"], panel["right"]) - max(vcb["left"], panel["left"])
            v_overlap = min(vcb["bottom"], panel["bottom"]) - max(vcb["top"], panel["top"])
            assert not (h_overlap > 0 and v_overlap > 0), (
                f"P1-9 FAIL: village-command-bar (Cíl/Hrozba row) OVERLAPS the "
                f"current-task panel at 1920×1080 by hOverlap={h_overlap} vOverlap={v_overlap}. "
                f"vcb.right={vcb['right']} must be <= panel.left={panel['left']}. "
                f"Add margin-right on .village-command-bar for the panel's reserved zone."
            )
        ev.screenshot("after")
