"""Round-15 BLOK A — slot contract: click never steals build.

Owner R15 goal: "prázdný slot → postavit; postavená budova → inspektor
s PRIMÁRNÍ akcí upgrade a SEKUNDÁRNÍ 'Otevřít' (sekce/obchod); routing
nikdy nekrade klik, když jde stavět."

R11-3 + R11-4 introduced auto-routing (workshop/barracks → Army,
market → openMarketModal) that fired unconditionally on `selectBuildingPlot`.
Owner's R15 playtest hit two regressions:
  * empty barracks/workshop slot click jumps to an empty Army tab → the
    game is unbuildable because the click never reaches the Build CTA.
  * empty market slot opens the trade modal (with no wares because
    unbuilt) instead of the Build CTA.

R15-A fix (village.js:selectBuildingPlot): ALWAYS render the inspector.
Secondary "Open <section>" CTAs (`workshop-arm-cta`, `barracks-open-cta`,
`market-open-cta`) live inside the inspector, visible only when `lv >= 1`.

This test proves the contract on BOTH fresh (barracks lv=0) AND aged
(barracks lv >= 1) worlds — the owner-rule "reprodukuj na fresh I aged
světě" R15 KROK 0b guardrail.
"""

from __future__ import annotations

import pytest


def _boot_play(ev, base_url, pid, tok):
    ev.set_viewport("desktop_hd")
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3000)


def _click_building_plot(ev, building_id):
    """Fire selectBuildingPlot(id) directly — proxy for a click on the
    building's SVG/DOM slot. The routing fix is inside the function
    itself, so this is a fair proof-of-fix (the DOM slot's onclick just
    invokes selectBuildingPlot)."""
    return ev.eval(
        f"(function(){{"
        f"if(typeof selectBuildingPlot!=='function') return {{missing:true}};"
        f"selectBuildingPlot({building_id!r});"
        f"return {{"
        f"  onArmy: !!(window.S && window.S.tab === 'army'),"
        f"  onMap: !!(window.S && window.S.tab === 'map'),"
        f"  marketOpen: !!document.querySelector('[data-testid=\"market-modal\"]'),"
        f"  inspectorOpen: !!document.querySelector('[data-testid=\"inspector-build-cta\"]'),"
        f"  buildCtaLabel: (function(){{const b=document.querySelector('[data-testid=\"inspector-build-cta\"]'); return b?(b.textContent||'').trim():null;}})(),"
        f"  hasWorkshopArm: !!document.querySelector('[data-testid=\"workshop-arm-cta\"]'),"
        f"  hasBarracksOpen: !!document.querySelector('[data-testid=\"barracks-open-cta\"]'),"
        f"  hasMarketOpen: !!document.querySelector('[data-testid=\"market-open-cta\"]'),"
        f"}};"
        f"}})()"
    )


@pytest.mark.xdist_group(name="heavy_io")
def test_r15a_fresh_slot_click_opens_inspector_with_build_cta_v1(ui_harness_base_url) -> None:
    """Fresh guest: click on unbuilt barracks/workshop/market opens the
    inspector with the Build CTA — no auto-routing to Army/Market steals
    the click."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r15a_fresh_slot_click", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)

        for building in ("barracks", "workshop", "market"):
            info = _click_building_plot(ev, building)
            assert not info.get("missing"), f"R15-A fresh FAIL: selectBuildingPlot missing"
            assert info.get("inspectorOpen"), (
                f"R15-A fresh FAIL: clicking unbuilt '{building}' didn't render the "
                f"inspector-build-cta. info={info!r}. The click was stolen by R11-3/R11-4 auto-route."
            )
            assert not info.get("onArmy"), (
                f"R15-A fresh FAIL: clicking unbuilt '{building}' jumped to Army tab. "
                f"info={info!r}. This is the regression owner reported."
            )
            assert not info.get("marketOpen"), (
                f"R15-A fresh FAIL: clicking unbuilt '{building}' opened market modal. "
                f"info={info!r}."
            )
            # No secondary open CTAs for lv=0
            assert not info.get("hasWorkshopArm"), f"R15-A fresh: workshop-arm-cta leaked to lv=0. info={info!r}"
            assert not info.get("hasBarracksOpen"), f"R15-A fresh: barracks-open-cta leaked to lv=0. info={info!r}"
            assert not info.get("hasMarketOpen"), f"R15-A fresh: market-open-cta leaked to lv=0. info={info!r}"
            # Close inspector before next iteration
            ev.eval(
                "(function(){const b=document.querySelector('[data-testid=\"inspector-close\"]'); if(b) b.click();})()"
            )
            ev.eval("new Promise(r=>setTimeout(r,200))")
        ev.screenshot("fresh_slot_inspector")


@pytest.mark.xdist_group(name="heavy_io")
def test_r15a_aged_slot_click_inspector_has_secondary_open_cta_v1(aged_world) -> None:
    """Aged world (barracks/workshop/market lv >= 1): click opens the
    inspector with PRIMARY upgrade CTA AND the SECONDARY open-section CTA
    for that specific building. Owner rule: primary = upgrade, secondary
    = open. Never a click-steal."""
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid, tok = ctx["player_id"], ctx["session_token"]

    with UIEvidence(slice="p1_r15a_aged_slot_click", base_url=base_url, headless=True) as ev:
        _boot_play(ev, base_url, pid, tok)
        # Explicit refresh so S.status reflects aged builds
        ev.eval("if(typeof window.refresh==='function') window.refresh(true);")
        ev.eval("new Promise(r=>setTimeout(r,1500))")

        for building, testid_open in (
            ("workshop", "workshop-arm-cta"),
            ("barracks", "barracks-open-cta"),
            ("market", "market-open-cta"),
        ):
            info = _click_building_plot(ev, building)
            assert info.get("inspectorOpen"), (
                f"R15-A aged FAIL: clicking built '{building}' didn't render the "
                f"inspector. info={info!r}."
            )
            assert not info.get("onArmy"), (
                f"R15-A aged FAIL: clicking built '{building}' auto-jumped to Army. "
                f"Secondary CTA is fine but the click itself must not steal. info={info!r}"
            )
            # The specific secondary CTA for this building must be present
            key = {
                "workshop": "hasWorkshopArm",
                "barracks": "hasBarracksOpen",
                "market": "hasMarketOpen",
            }[building]
            assert info.get(key), (
                f"R15-A aged FAIL: built '{building}' inspector missing secondary "
                f"CTA '{testid_open}'. info={info!r}."
            )
            # Primary CTA label should be Upgrade (not Build) since lv >= 1
            label = (info.get("buildCtaLabel") or "").lower()
            assert "upgrade" in label or "vylep" in label, (
                f"R15-A aged FAIL: built '{building}' primary CTA label is '{label}', "
                f"expected 'Upgrade' / 'Vylepšit' since lv >= 1."
            )
            ev.eval(
                "(function(){const b=document.querySelector('[data-testid=\"inspector-close\"]'); if(b) b.click();})()"
            )
            ev.eval("new Promise(r=>setTimeout(r,200))")
        ev.screenshot("aged_slot_inspector")
