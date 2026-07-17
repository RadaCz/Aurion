"""CONTRACT std. 5 — a boot restored into the Reports tab must render it.

Playtester iteration 4, finding RB1: booting with the last scene tab =
reports (possible since CONTRACT-10's tab restore) left the founding
spinner ("Zakládám vesnici…") in #view forever — the Travian shell's
refresh render path deliberately skips the reports scene (poll renders
would eat scroll), and nothing else replaced the boot placeholder.

Behavioral pin on the real page: set aurion.tab.v1=reports before boot,
reload, and require (a) the founding spinner is gone, (b) the reports
scene rendered, (c) the reports tab is active.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_boot_into_reports_tab_renders_scene_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_rb1_boot_reports", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', "
            f"JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1');"
            f"localStorage.setItem('aurion_onboard_step','done');"
            f"localStorage.setItem('aurion.locale','en');"
            f"localStorage.setItem('aurion.tab.v1','reports');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=4000)

        state = ev.eval(
            """
            (function(){
              const v=document.getElementById('view');
              const txt=(v?v.innerText:'')||'';
              return {
                tab:S.tab,
                foundingSpinner: !!(document.getElementById('bootMsg')&&document.getElementById('bootMsg').offsetWidth),
                viewSample: txt.slice(0,120),
                reportsScene: /report|Report/.test(txt) || !!v.querySelector('[data-testid=reports-result],[data-testid^=reports-filter]')
              };
            })()
            """
        )
        assert state.get("tab") == "reports", f"tab restore lost ({state!r})"
        assert not state.get("foundingSpinner"), (
            f"CONTRACT std.5 FAIL: boot restored into Reports left the "
            f"founding spinner in #view forever (iter-4 RB1): {state!r}"
        )
        assert state.get("reportsScene"), (
            f"CONTRACT std.5 FAIL: Reports scene did not render on boot "
            f"({state!r})."
        )
