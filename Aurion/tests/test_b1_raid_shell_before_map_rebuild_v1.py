"""B1 (owner: Raid CTA reads as dead, ~900ms gap after the click).

openAttackModal used to run the view housekeeping — closeGameModal, switchTab,
and especially centerMapOnTile -> renderMap -> paintMapFromData (a synchronous
full-grid rebuild, ~900ms on an aged world) — BEFORE it painted the pending
"loading" shell. Because that whole prefix is synchronous up to the first fetch
await, the browser only painted once the rebuild finished, so the Raid click had
no on-screen feedback for ~1s.

Fix under test: paint the loading shell first, then yield one frame
(requestAnimationFrame) so the browser actually paints it, THEN run the map
rebuild. This test proves the ordering deterministically: when centerMapOnTile is
invoked during a raid open, the loading shell is already in the DOM. Pre-fix that
flag is false (rebuild ran first); post-fix it is true.
"""

from __future__ import annotations

import pytest


def _boot_play(ev, base_url, pid, tok):
    ev.set_viewport("desktop_hd")
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done'); localStorage.setItem('aurion.locale','en');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3500)


@pytest.mark.xdist_group(name="ui_harness")
def test_b1_loading_shell_paints_before_map_rebuild_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_b1_raid_shell_first", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)

        # Get onto the map with tiles rendered so centerMapOnTile -> renderMap hits
        # the cached (synchronous paintMapFromData) path, the ~900ms culprit.
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.mapgrid .tile')"):
                break

        # Instrument centerMapOnTile to snapshot whether the loading shell is in the
        # DOM at the moment it runs. openAttackModal calls the global by name, so a
        # window reassignment is picked up.
        ev.eval(
            """
            (function(){
              window.__b1 = {shellAtCenter: null, centerCalls: 0};
              const orig = window.centerMapOnTile;
              window.centerMapOnTile = function(x,y){
                window.__b1.centerCalls++;
                const has = !!document.querySelector('[data-testid="attack-modal-loading"]');
                if(window.__b1.shellAtCenter === null) window.__b1.shellAtCenter = has;  // first call = the raid open
                return (typeof orig === 'function') ? orig.apply(this, arguments) : undefined;
              };
            })();
            """
        )

        # Fire a raid open on any real coord. openAttackModal is async; we observe
        # after it has run past the shell paint + rAF yield into centerMapOnTile.
        opened = ev.eval(
            "(function(){ if(typeof openAttackModal!=='function') return false;"
            " openAttackModal(5,0,1); return true; })()"
        )
        assert opened, "B1 pre: openAttackModal global not present"

        shell_seen = False
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,150))")
            if ev.eval("(window.__b1&&window.__b1.centerCalls)||0"):
                break
            if ev.eval("!!document.querySelector('[data-testid=\"attack-modal-loading\"]')"):
                shell_seen = True

        state = ev.eval("window.__b1 || {}")
        assert int(state.get("centerCalls") or 0) >= 1, (
            f"B1 pre: centerMapOnTile was never called during the raid open ({state!r})"
        )
        assert state.get("shellAtCenter") is True, (
            "B1 FAIL: the loading shell was NOT in the DOM when centerMapOnTile ran — "
            "the ~900ms map rebuild still precedes the shell, so the Raid CTA reads as "
            f"dead. state={state!r}, shell_ever_seen_before_center={shell_seen}"
        )
        ev.screenshot("b1_raid_loading_shell")
