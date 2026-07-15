"""Round-11 R11-6 (owner playtest 15.7.: "Aliance 'Action rejected:
not_found': create nefunguje. Aliance jsou A3/A4 scope — SCHOVEJ").
Guard: no alliance CTAs / cards / join-buttons reachable in the UI
after R11-6 hide. DECISIONS.md records the scope call.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_no_alliance_ctas_in_ui_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_alliance_hidden", base_url=ui_harness_base_url, headless=True) as ev:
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

        # 1. vsUiHidden("alliance") must return true — proves the short-circuit
        vs_hides = ev.eval("typeof vsUiHidden==='function' ? vsUiHidden('alliance') : null")
        assert vs_hides is True, f"R11-6 STEP 1: vsUiHidden('alliance') did not return true (got {vs_hides!r})"

        # 2. If Kingdom hub opens, the alliance card must be absent
        if ev.eval("typeof openKingdomHubModal==='function'"):
            ev.eval("openKingdomHubModal()")
            ev.eval("new Promise(r=>setTimeout(r,900))")
            has_alliance_card = ev.eval(
                "!!document.querySelector('[data-testid=\"kingdom-card-alliance\"]')"
            )
            assert not has_alliance_card, "R11-6 STEP 2: kingdom-card-alliance still rendered"
            ev.eval("if(typeof closeGameModal==='function') closeGameModal();")

        # 3. Season strip must not render the alliance-join CTA
        strip_has_join = ev.eval(
            "!!document.querySelector('.ss-join, [onclick*=\"joinAllianceFromStrip\"]')"
        )
        assert not strip_has_join, "R11-6 STEP 3: alliance-join CTA still in season strip"

        ev.screenshot("after_alliance_hidden_verify")
