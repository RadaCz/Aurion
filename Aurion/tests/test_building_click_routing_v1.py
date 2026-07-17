"""Village slot-click contract (GAME_CONTRACT art.2), current behavior.

History: R11-3/R11-4 auto-routed a building slot click to another tab
(workshop/barracks → Army, market → trade modal). R15 BLOK A
(2026-07-16, see village.js `selectBuildingPlot`) INTENTIONALLY removed
that: an owner playtest hit two regressions — an empty barracks/workshop
slot jumped to an empty Army tab (game unbuildable) and an empty market
slot opened a wares-less trade modal. The contract-correct behavior now:
a slot click SELECTS the plot and opens the building inspector with the
Build/Upgrade CTA; the "Open <section>" affordance is a secondary CTA
inside the inspector, visible only once the building is built. These
tests were updated from the superseded R11-3 "jump to Army" assertions
to the R15 slot-contract (DECISIONS.md 2026-07-17).

Click harness proof (real DOM clicks on `.village-slot.bld-sil-*`):
  - Click workshop slot → inspector opens on Village tab, selectedBuilding
    == 'workshop', Build CTA present (fresh guest) / Upgrade CTA (built).
  - Click barracks slot → inspector opens on Village tab, Build CTA.
  - No 'Zbrojnice' label leaks (i18n one-name-per-building guard).
"""

from __future__ import annotations

import uuid

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_click_kovarna_opens_workshop_direct_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_click_kovarna", base_url=ui_harness_base_url, headless=True) as ev:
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
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Village')?.click()")
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.village-slot.bld-sil-workshop')"):
                break

        clicked = ev.eval(
            "(function(){const el=document.querySelector('.village-slot.bld-sil-workshop');if(!el)return false;el.click();return true;})()"
        )
        assert clicked, "R11-3 STEP 1 FAIL: no .village-slot.bld-sil-workshop in DOM to click"
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        state = ev.eval(
            "({activeTab: window.S && S.tab, selectedBuilding: window.S && S.selectedBuilding, inspectorOpen: !!document.querySelector('#inspectorDrawer.open'), buildCta: !!document.querySelector('[data-testid=\"inspector-build-cta\"]'), slotName: (document.querySelector('[data-testid=\"inspector-slot-name\"]')||{}).textContent})"
        )
        ev.screenshot("after_kovarna_click")
        # R15 BLOK A (see village.js selectBuildingPlot): a slot click NEVER
        # steals a tab-switch anymore. R11-3/R11-4 auto-routed workshop→Army;
        # R15 removed that (owner playtest hit "empty slot click jumps to empty
        # Army tab / unbuildable"). Contract-correct now (GAME_CONTRACT art.2):
        # clicking the workshop slot SELECTS it and opens the building inspector
        # with the Build/Upgrade CTA; the "Open <section>" affordance is a
        # secondary CTA inside the inspector, visible only once built.
        assert state.get("activeTab") == "village", (
            f"R15 slot-contract FAIL: Kovárna click must stay on Village (inspector), "
            f"not switch tabs. state={state!r}"
        )
        assert state.get("selectedBuilding") == "workshop", (
            f"R15 slot-contract FAIL: Kovárna click did not select the workshop plot. state={state!r}"
        )
        assert state.get("inspectorOpen") and state.get("buildCta"), (
            f"R15 slot-contract FAIL: workshop inspector with a Build CTA did not open. state={state!r}"
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_click_kovarna_opens_workshop_drawer_when_unlocked_v1(ui_harness_base_url) -> None:
    """R15 slot-contract, BUILT-building variant: clicking a slot whose
    building is already built opens the building inspector with the
    Upgrade CTA (the fresh-guest sibling exercises the unbuilt/Build
    branch). Proves the R15 inspector path for both build states.

    Seeds a workshop lvl 1 via API (harness setup only — the CLICK is
    still the real DOM click on the village slot).
    """
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_click_kovarna_unlocked", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        # HARNESS SETUP (not a proof): build workshop + tick to lvl 1 so the
        # clicked slot inspects a BUILT building (Upgrade CTA branch).
        ev.api_post_json(
            "/api/game/quick/build?building=workshop",
            {"player_id": pid, "session_token": tok,
             "client_request_id": f"r11_audit_bld_{uuid.uuid4().hex}"},
        )
        for _ in range(15):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            blds = ((st.get("village") or {}).get("buildings") or {})
            if int(blds.get("workshop") or 0) >= 1:
                break
        assert int(((st.get("village") or {}).get("buildings") or {}).get("workshop") or 0) >= 1, (
            "R15 pre: workshop never reached lvl 1"
        )

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Village')?.click()")
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.village-slot.bld-sil-workshop')"):
                break

        clicked = ev.eval(
            "(function(){const el=document.querySelector('.village-slot.bld-sil-workshop');if(!el)return false;el.click();return true;})()"
        )
        assert clicked, "R11-audit STEP 1 FAIL: no .village-slot.bld-sil-workshop in DOM"
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        state = ev.eval(
            """
            (function(){
              const cta = document.querySelector('[data-testid="inspector-build-cta"]');
              return {
                activeTab: window.S && S.tab,
                selectedBuilding: window.S && S.selectedBuilding,
                inspectorOpen: !!document.querySelector('#inspectorDrawer.open'),
                ctaText: cta ? (cta.textContent||'').trim() : null,
                slotName: (document.querySelector('[data-testid="inspector-slot-name"]')||{}).textContent,
              };
            })();
            """
        )
        ev.screenshot("after_kovarna_click_unlocked")
        # R15 slot-contract, BUILT variant: clicking the (built lv1) workshop
        # slot opens its inspector on the Village tab with the Upgrade CTA —
        # never a tab switch.
        assert state.get("activeTab") == "village", (
            f"R15 slot-contract FAIL: built-workshop click must stay on Village. state={state!r}"
        )
        assert state.get("selectedBuilding") == "workshop", (
            f"R15 slot-contract FAIL: built-workshop click did not select the workshop plot. state={state!r}"
        )
        assert state.get("inspectorOpen") and state.get("ctaText"), (
            f"R15 slot-contract FAIL: built-workshop inspector with an Upgrade CTA did not open. state={state!r}"
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_click_kasarna_opens_army_training_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_click_kasarna", base_url=ui_harness_base_url, headless=True) as ev:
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
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Village')?.click()")
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.village-slot.bld-sil-barracks')"):
                break

        clicked = ev.eval(
            "(function(){const el=document.querySelector('.village-slot.bld-sil-barracks');if(!el)return false;el.click();return true;})()"
        )
        assert clicked, "R11-3 STEP 1 FAIL: no .village-slot.bld-sil-barracks in DOM"
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        state = ev.eval(
            "({activeTab: window.S && S.tab, selectedBuilding: window.S && S.selectedBuilding, inspectorOpen: !!document.querySelector('#inspectorDrawer.open'), buildCta: !!document.querySelector('[data-testid=\"inspector-build-cta\"]')})"
        )
        ev.screenshot("after_kasarna_click")
        # R15 slot-contract: clicking the barracks slot opens its building
        # inspector on the Village tab (Build/Upgrade CTA), not a tab switch.
        assert state.get("activeTab") == "village", (
            f"R15 slot-contract FAIL: Kasárna click must stay on Village (inspector). state={state!r}"
        )
        assert state.get("selectedBuilding") == "barracks", (
            f"R15 slot-contract FAIL: Kasárna click did not select the barracks plot. state={state!r}"
        )
        assert state.get("inspectorOpen") and state.get("buildCta"), (
            f"R15 slot-contract FAIL: barracks inspector with a Build CTA did not open. state={state!r}"
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_no_zbrojnice_label_leaks_to_ui_v1(ui_harness_base_url) -> None:
    """Guard: after R11-3 i18n rename, no 'Zbrojnice' should appear anywhere in
    rendered UI (owner: one name per building, Kovárna is the canonical CZ)."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_no_zbrojnice", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
            f"localStorage.setItem('aurion_locale','cs');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        # Visit Army tab where the drawer title lives
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Army')?.click()")
        ev.eval("new Promise(r=>setTimeout(r,1000))")

        found = ev.eval(
            "document.body.innerText.includes('Zbrojnice')"
        )
        assert not found, "R11-3 guard FAIL: 'Zbrojnice' still leaks into rendered UI"
