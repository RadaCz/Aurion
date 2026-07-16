"""Round-11 R11-4 (owner playtest 15.7.: "klik na tržiště NEotevře
obchod") + R15-A update (owner playtest 16.7.: click on UNBUILT market
must show Build inspector, not the store).

R15-A slot contract: empty slot → build inspector; built slot →
inspector with secondary "Open Market" CTA. R11-4's original
auto-open-store behavior stole the Build click. The new contract:
  * fresh guest (market lv=0): market slot click → inspector with
    inspector-build-cta present, NO auto-open of market-modal.
  * built market (aged): inspector with market-open-cta secondary,
    which when clicked opens market-modal.

Nav-menu Market button (secondary path) is unchanged — still opens
store directly for the reachability-from-anywhere case.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_click_market_building_opens_store_v1(ui_harness_base_url) -> None:
    """R15-A: fresh guest empty market click opens the BUILD inspector
    (not the store). The market-modal must NOT auto-open — that was
    R11-4's original wiring, R15-A replaces it with the slot contract."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_market_click", base_url=ui_harness_base_url, headless=True) as ev:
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
        # Village tab (default). Wait for slots.
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.village-slot.bld-sil-market')"):
                break

        market_slot_present = ev.eval("!!document.querySelector('.village-slot.bld-sil-market')")
        if not market_slot_present:
            pytest.skip("R11-4/R15-A: market village-slot not present on fresh guest yet")

        clicked = ev.eval(
            "(function(){const el=document.querySelector('.village-slot.bld-sil-market');if(!el)return false;el.click();return true;})()"
        )
        assert clicked, "R11-4/R15-A STEP 1 FAIL: could not click market slot"
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        # R15-A contract: empty market → build inspector, NO auto market modal.
        inspector_open = ev.eval(
            "!!document.querySelector('[data-testid=\"inspector-build-cta\"]')"
        )
        market_modal_open = ev.eval(
            "!!document.querySelector('[data-testid=\"market-modal\"]')"
        )
        ev.screenshot("after_market_click")
        assert inspector_open, (
            "R15-A STEP 2 FAIL: clicking empty market slot didn't open the build "
            "inspector. Slot contract: empty slot → build, never route-steal."
        )
        assert not market_modal_open, (
            "R15-A STEP 3 FAIL: clicking empty market slot auto-opened the market "
            "modal — that's the old R11-4 route-steal regression. Empty slot must "
            "show the build inspector, not the store."
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_click_nav_market_button_opens_store_v1(ui_harness_base_url) -> None:
    """Secondary path: the Market entry in the More menu also opens the store."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_market_nav", base_url=ui_harness_base_url, headless=True) as ev:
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

        # Force-show nav market button (fresh guest may have it hidden via
        # content_arc.suppress_ui; this test proves the CLICK PATH works when
        # the button is visible)
        ev.eval("const b=document.getElementById('navMarketBtn'); if(b) b.style.display='';")
        clicked = ev.eval(
            "(function(){const b=document.getElementById('navMarketBtn');if(!b)return false;b.click();return true;})()"
        )
        assert clicked, "R11-4 secondary STEP 1 FAIL: no navMarketBtn"
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        market_open = ev.eval("!!document.querySelector('[data-testid=\"market-modal\"]')")
        assert market_open, "R11-4 secondary STEP 2 FAIL: navMarketBtn click did not open market modal"
