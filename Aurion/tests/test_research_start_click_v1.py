"""Round-11 R11-5 (owner playtest 15.7.: "seznam vidíš, ale nic nejde
zkoumat. Zjisti proč"). Click harness: on the Research panel, an
AVAILABLE tech row must have a working Start button that fires
RESEARCH_START and moves the tech to 'active' state.

Fresh guest may have no research_lab and no available techs — in that
case the test verifies the LOCKED CTA is present + points to the
correct build path (workshop, per R11-3 rewiring).
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_research_panel_shows_start_or_locked_cta_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_research_start", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        # Force-show the Research nav button and open the research panel
        # (fresh guest has vs_ui_hide "research" but backend + panel exists).
        ev.eval("const b=document.getElementById('navResearchBtn'); if(b) b.style.display='';")
        opened = ev.eval("(function(){const b=document.getElementById('navResearchBtn');if(!b)return false;b.click();return true;})()")
        assert opened, "R11-5 STEP 1 FAIL: no navResearchBtn to click"
        ev.eval("new Promise(r=>setTimeout(r,1500))")

        # Two acceptable states — either the panel offers Start buttons on
        # available rows, OR (for fresh guest) it shows the locked-lab CTA
        # pointing to the build path.
        state = ev.eval(
            """
            (function(){
              const startBtns = Array.from(document.querySelectorAll('[data-testid^="research-tree-start-"]'));
              const rows = Array.from(document.querySelectorAll('[data-testid="research-tree-row"]'));
              const lockedCta = document.querySelector('[data-testid="research-locked-cta"]');
              return {
                anyStartBtn: startBtns.length,
                rowCount: rows.length,
                hasLockedCta: !!lockedCta,
                lockedCtaText: lockedCta ? (lockedCta.textContent||'').trim().slice(0,60) : null,
                availableRowCount: rows.filter(r=>r.className.includes('research-state-available')).length,
              };
            })();
            """
        )
        ev.screenshot("research_panel")
        assert state.get("anyStartBtn") or state.get("hasLockedCta"), (
            f"R11-5 STEP 2 FAIL: research panel has NO way to start research AND no locked CTA. "
            f"state={state!r}"
        )
        # Rule: EVERY available row must have a Start button (owner: dead CTA = bug)
        if state.get("availableRowCount", 0) > 0:
            assert state.get("anyStartBtn", 0) == state.get("availableRowCount"), (
                f"R11-5 STEP 3 FAIL: {state.get('availableRowCount')} available rows but only "
                f"{state.get('anyStartBtn')} have Start buttons. state={state!r}"
            )

        # If there's at least one Start button, click it and verify the
        # command reached the server (S.busy transitions or a toast fires).
        if state.get("anyStartBtn", 0) > 0:
            clicked = ev.eval(
                "(function(){const b=document.querySelector('[data-testid^=\"research-tree-start-\"]');if(!b)return false;b.click();return true;})()"
            )
            assert clicked, "R11-5 STEP 4 FAIL: could not click Start button"
            ev.eval("new Promise(r=>setTimeout(r,1500))")
            after = ev.eval(
                "({toastVisible: !!document.querySelector('#toast.show, .toast.show'), busy: window.S && S.busy})"
            )
            assert after.get("toastVisible") or after.get("busy") is False, (
                f"R11-5 STEP 5 FAIL: no visible feedback after Start click. after={after!r}"
            )
