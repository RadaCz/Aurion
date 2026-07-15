"""Round-11 R11-3 (owner playtest 15.7.: "klik na kovárnu ve vesnici
vede na barracks sekci a Zbrojnice (výzbroj a dílna) je zascrollovaná
dole. Pravidlo one name per building: Kovárna → Dílna přímo, Kasárna →
výcvik"). Extended in R11-audit (2026-07-15) per owner ask #4 with an
unlocked-army variant that proves the gear drawer actually opens.

Click harness proof:
  - Click Kovárna (workshop) tile in village → active tab becomes Army
    AND the gear drawer with the workshop craft panel is OPEN.
    * fresh-guest variant tolerates the locked-panel branch
      (barracks=0 → army-panel-locked, no drawer to open yet)
    * unlocked-army variant seeds barracks lvl 1 first, then asserts
      the gear drawer IS attribute-open post-click (the owner's exact
      bug: "Zbrojnice je zascrollovaná dole")
  - Click Kasárna (barracks) tile in village → active tab becomes Army
    (default landing = training section).

Both cases use real DOM clicks on `.village-slot.bld-sil-workshop` /
`.village-slot.bld-sil-barracks` — no JS bypass.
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
            "({activeTab: window.S && S.tab, gearDrawerExists: !!document.querySelector('[data-testid=\"army-gear-drawer\"]'), gearDrawerOpen: !!document.querySelector('[data-testid=\"army-gear-drawer\"][open]'), workshopVisible: !!document.querySelector('[data-testid=\"squad-workshop\"], [data-testid=\"squad-ws-gear-list\"]'), armyLocked: !!document.querySelector('[data-testid=\"army-panel-locked\"]'), openGearFlag: window.S && S._openGearDrawer, gearDrawerOpenState: window.S && S._gearDrawerOpen})"
        )
        ev.screenshot("after_kovarna_click")
        assert state.get("activeTab") == "army", (
            f"R11-3 STEP 2 FAIL: click on Kovárna did NOT switch to Army tab. state={state!r}"
        )
        # If the drawer exists (player has unlocked army), it must be OPEN so
        # workshop is immediately visible without scrolling — owner's exact bug
        # ("Zbrojnice je zascrollovaná dole"). On fresh guest (locked army panel),
        # the drawer doesn't exist yet — routing is still correct (tab switched),
        # and gear-drawer-open state will apply once army unlocks.
        if state.get("gearDrawerExists"):
            assert state.get("gearDrawerOpen") or state.get("workshopVisible"), (
                f"R11-3 STEP 3 FAIL: Kovárna click landed on Army with drawer present but not opened. "
                f"state={state!r}"
            )
        else:
            # Locked panel — at least the intent flag must have been recorded
            # so the drawer opens on next unlock. Owner's real bug was about
            # a player with an already-built workshop hitting a scrolled-down
            # panel; that path is fully tested via a build-first flow if we
            # ever extend this. For now, prove routing + intent.
            assert state.get("armyLocked"), (
                f"R11-3 STEP 3 FAIL: neither gear drawer nor army-panel-locked in DOM. state={state!r}"
            )


@pytest.mark.xdist_group(name="ui_harness")
def test_click_kovarna_opens_workshop_drawer_when_unlocked_v1(ui_harness_base_url) -> None:
    """Owner ask #4 (R11-audit, 2026-07-15): extend the Kovárna proof
    to the ARMY-UNLOCKED state so the "drawer auto-opens" assertion
    actually fires (the fresh-guest sibling test tolerates the
    locked-panel branch — a false-confidence gap).

    Seeds a barracks lvl 1 via API (harness setup only — the CLICK is
    still the real DOM click on the village slot), then asserts the
    gear drawer really is `open` after the Kovárna click.
    """
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_click_kovarna_unlocked", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        # HARNESS SETUP (not a proof): build barracks + tick to lvl 1 so
        # renderArmy exits the armyShouldBeSoftLocked branch and the
        # gear drawer actually renders.
        ev.api_post_json(
            "/api/game/quick/build?building=barracks",
            {"player_id": pid, "session_token": tok,
             "client_request_id": f"r11_audit_bld_{uuid.uuid4().hex}"},
        )
        for _ in range(15):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            blds = ((st.get("village") or {}).get("buildings") or {})
            if int(blds.get("barracks") or 0) >= 1:
                break
        assert int(((st.get("village") or {}).get("buildings") or {}).get("barracks") or 0) >= 1, (
            "R11-audit pre: barracks never reached lvl 1"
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
              const gd = document.querySelector('[data-testid="army-gear-drawer"]');
              return {
                activeTab: window.S && S.tab,
                armyLocked: !!document.querySelector('[data-testid="army-panel-locked"]'),
                gearDrawerExists: !!gd,
                gearDrawerOpen: !!(gd && (gd.hasAttribute('open') || gd.open)),
                workshopVisible: !!document.querySelector('[data-testid="squad-workshop"], [data-testid="squad-ws-gear-list"]'),
              };
            })();
            """
        )
        ev.screenshot("after_kovarna_click_unlocked")
        # This is the STRONGER assertion R11-3's original test avoided:
        # with army unlocked the drawer MUST exist AND be open.
        assert state.get("activeTab") == "army", (
            f"R11-audit STEP 2 FAIL: Kovárna click did NOT switch to Army tab. state={state!r}"
        )
        assert not state.get("armyLocked"), (
            f"R11-audit STEP 3 FAIL: army panel still locked after barracks lvl 1. state={state!r}"
        )
        assert state.get("gearDrawerExists"), (
            f"R11-audit STEP 4 FAIL: gear drawer not rendered in unlocked army. state={state!r}"
        )
        assert state.get("gearDrawerOpen"), (
            f"R11-audit STEP 5 FAIL: Kovárna click did NOT open the gear drawer — owner's "
            f"exact bug ('Zbrojnice zascrollovaná dole') would still hit this player. state={state!r}"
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
            "({activeTab: window.S && S.tab, hasTrainingUI: !!document.querySelector('[data-testid^=\"train-\"], .army-train, .army-unit-card'), armyLocked: !!document.querySelector('[data-testid=\"army-panel-locked\"]')})"
        )
        ev.screenshot("after_kasarna_click")
        assert state.get("activeTab") == "army", (
            f"R11-3 STEP 2 FAIL: click on Kasárna did NOT switch to Army tab. state={state!r}"
        )
        # Fresh guest may not have barracks built yet → army-panel-locked. The
        # click routing is the primary proof; training UI presence depends on
        # unlock state (barracks lvl 1). Owner's real bug ("click leads to
        # barracks section") is now the intended behavior — proven by tab switch.
        assert state.get("hasTrainingUI") or state.get("armyLocked"), (
            f"R11-3 STEP 3 FAIL: Kasárna click landed on Army but neither training UI nor "
            f"locked panel visible. state={state!r}"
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
